// tailproxy exposes one HTTP listener through Tailscale's embedded network.
// It never forwards arbitrary host ports or advertises cluster routes.
package main

import (
	"context"
	"crypto/sha256"
	"crypto/subtle"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"log"
	"net/http"
	"net/http/httputil"
	"net/url"
	"os"
	"os/signal"
	"path/filepath"
	"strings"
	"syscall"
	"time"

	"tailscale.com/tsnet"
)

func apiProxy(target *url.URL) http.Handler {
	proxy := httputil.NewSingleHostReverseProxy(target)
	proxy.FlushInterval = -1 // Flush streamed LLM tokens immediately.
	proxy.ErrorLog = log.New(os.Stderr, "upstream: ", log.LstdFlags)
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/health" && !strings.HasPrefix(r.URL.Path, "/v1/") {
			http.NotFound(w, r)
			return
		}
		proxy.ServeHTTP(w, r)
	})
}

func authenticatedWebProxy(credentialsPath string) (http.Handler, error) {
	data, err := os.ReadFile(credentialsPath)
	if err != nil {
		return nil, err
	}
	var credentials struct {
		Username string `json:"username"`
		Password string `json:"password"`
	}
	if err := json.Unmarshal(data, &credentials); err != nil {
		return nil, err
	}
	if credentials.Username == "" || credentials.Password == "" {
		return nil, errors.New("empty web credentials")
	}
	wantUser := sha256.Sum256([]byte(credentials.Username))
	wantPass := sha256.Sum256([]byte(credentials.Password))
	target, _ := url.Parse("http://127.0.0.1:4096")
	proxy := httputil.NewSingleHostReverseProxy(target)
	proxy.FlushInterval = -1
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		username, password, ok := r.BasicAuth()
		user := sha256.Sum256([]byte(username))
		pass := sha256.Sum256([]byte(password))
		if !ok || subtle.ConstantTimeCompare(user[:], wantUser[:]) != 1 || subtle.ConstantTimeCompare(pass[:], wantPass[:]) != 1 {
			w.Header().Set("WWW-Authenticate", `Basic realm="OpenCode", charset="UTF-8"`)
			http.Error(w, "Authentication required", http.StatusUnauthorized)
			return
		}
		proxy.ServeHTTP(w, r)
	}), nil
}

// Native DeepSeek launch-token/cookie authentication remains enforced upstream.
// Preserve Host and Origin so its configured browser trust checks still apply.
func deepseekProxy(target *url.URL) http.Handler {
	proxy := httputil.NewSingleHostReverseProxy(target)
	proxy.FlushInterval = -1
	return proxy
}

func run() error {
	state := flag.String("state", "", "Private persistent tsnet state directory")
	name := flag.String("hostname", "pitt-qwen-svs64", "Tailnet device name")
	mode := flag.String("mode", "login", "login, check (CPU only), or proxy")
	webCredentials := flag.String("web-credentials", "", "Enable authenticated OpenCode on Tailscale port 4096 using this private credentials JSON")
	deepseek := flag.Bool("deepseek", false, "Expose the native-authenticated DeepSeek web UI on Tailscale port 3080")
	demo := flag.Bool("demo", false, "Expose the multi-agent demo UI on Tailscale port 7000")
	duration := flag.Duration("duration", 15*time.Minute, "Maximum process lifetime, including authentication")
	flag.Parse()
	if *state == "" || !filepath.IsAbs(*state) {
		return errors.New("--state must be an absolute private directory")
	}
	if *mode != "login" && *mode != "check" && *mode != "proxy" {
		return errors.New("invalid --mode")
	}
	if *duration <= 0 {
		return errors.New("duration must be positive")
	}
	if err := os.MkdirAll(*state, 0700); err != nil {
		return err
	}
	if err := os.Chmod(*state, 0700); err != nil {
		return err
	}
	lock, err := os.OpenFile(filepath.Join(*state, "session.lock"), os.O_CREATE|os.O_RDWR, 0600)
	if err != nil {
		return err
	}
	defer lock.Close()
	if err := syscall.Flock(int(lock.Fd()), syscall.LOCK_EX|syscall.LOCK_NB); err != nil {
		return fmt.Errorf("another Tailscale session owns this identity; stop it before starting a job: %w", err)
	}
	defer syscall.Flock(int(lock.Fd()), syscall.LOCK_UN)
	sigctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	ctx, cancel := context.WithTimeout(sigctx, *duration)
	defer cancel()
	node := &tsnet.Server{Dir: *state, Hostname: *name, UserLogf: log.Printf}
	defer node.Close()
	status, err := node.Up(ctx)
	if err != nil {
		return fmt.Errorf("Tailscale authentication/connectivity: %w", err)
	}
	host := ""
	if status.Self != nil {
		host = strings.TrimSuffix(status.Self.DNSName, ".")
	}
	if host == "" && len(status.TailscaleIPs) > 0 {
		host = status.TailscaleIPs[0].String()
	}
	endpoint := "http://" + host + ":8000/v1"
	metadata := map[string]any{"hostname": host, "ips": status.TailscaleIPs, "base_url": endpoint, "mode": *mode, "connected_at": time.Now().UTC().Format(time.RFC3339)}
	data, _ := json.MarshalIndent(metadata, "", "  ")
	if err := os.WriteFile(filepath.Join(*state, "last-session.json"), append(data, '\n'), 0600); err != nil {
		return err
	}
	fmt.Println("Tailscale authenticated. API base URL:", endpoint)
	if *mode == "login" {
		return nil
	}
	target, _ := url.Parse("http://127.0.0.1:8000")
	var handler http.Handler = apiProxy(target)
	if *mode == "check" {
		handler = http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			if r.URL.Path != "/health" {
				http.NotFound(w, r)
				return
			}
			w.Header().Set("Content-Type", "application/json")
			fmt.Fprintln(w, `{"status":"tailscale-connected","gpu_used":false}`)
			log.Print("CPU connectivity check received")
		})
	}
	listener, err := node.Listen("tcp", ":8000")
	if err != nil {
		return err
	}
	defer listener.Close()
	server := &http.Server{Handler: handler, ReadHeaderTimeout: 15 * time.Second, IdleTimeout: 60 * time.Second}
	done := make(chan error, 3)
	var webServer *http.Server
	if *webCredentials != "" {
		if *mode != "proxy" {
			return errors.New("web listener requires proxy mode")
		}
		handler, err := authenticatedWebProxy(*webCredentials)
		if err != nil {
			return err
		}
		webListener, err := node.Listen("tcp", ":4096")
		if err != nil {
			return err
		}
		defer webListener.Close()
		webServer = &http.Server{Handler: handler, ReadHeaderTimeout: 15 * time.Second, IdleTimeout: 60 * time.Second}
		defer webServer.Close()
		go func() { done <- webServer.Serve(webListener) }()
		fmt.Println("OpenCode browser URL: http://" + host + ":4096")
	}

	if *deepseek {
		if *mode != "proxy" {
			return errors.New("DeepSeek listener requires proxy mode")
		}
		target, _ := url.Parse("http://127.0.0.1:3080")
		dsListener, err := node.Listen("tcp", ":3080")
		if err != nil {
			return err
		}
		defer dsListener.Close()
		dsServer := &http.Server{Handler: deepseekProxy(target), ReadHeaderTimeout: 15 * time.Second, IdleTimeout: 60 * time.Second}
		defer dsServer.Close()
		go func() { done <- dsServer.Serve(dsListener) }()
		fmt.Println("DeepSeek browser URL: http://" + host + ":3080 (native sign-in link required)")
	}

	// Multi-agent demo UI. FlushInterval -1 matters: the page streams
	// server-sent events, which buffering would stall.
	if *demo {
		if *mode != "proxy" {
			return errors.New("demo listener requires proxy mode")
		}
		target, _ := url.Parse("http://127.0.0.1:7000")
		demoListener, err := node.Listen("tcp", ":7000")
		if err != nil {
			return err
		}
		defer demoListener.Close()
		demoServer := &http.Server{Handler: deepseekProxy(target), ReadHeaderTimeout: 15 * time.Second, IdleTimeout: 300 * time.Second}
		defer demoServer.Close()
		go func() { done <- demoServer.Serve(demoListener) }()
		fmt.Println("Demo browser URL: http://" + host + ":7000")
	}
	go func() { done <- server.Serve(listener) }()
	fmt.Printf("Tailscale %s listener ready on port 8000; lifetime limit %s.\n", *mode, *duration)
	select {
	case <-ctx.Done():
		shutctx, end := context.WithTimeout(context.Background(), 3*time.Second)
		defer end()
		if err := server.Shutdown(shutctx); err != nil {
			server.Close()
		}
		if webServer != nil {
			webServer.Close()
		}
		fmt.Println("Tailscale session stopped; persistent login retained.")
		return nil
	case err := <-done:
		if errors.Is(err, http.ErrServerClosed) {
			return nil
		}
		return err
	}
}

func main() {
	syscall.Umask(0077)
	if err := run(); err != nil {
		log.Print(err)
		os.Exit(1)
	}
}
