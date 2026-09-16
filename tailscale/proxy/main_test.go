package main

import (
	"bufio"
	"fmt"
	"net/http"
	"net/http/httptest"
	"net/url"
	"os"
	"path/filepath"
	"testing"
	"time"
)

func TestProxyRejectsNonAPIPaths(t *testing.T) {
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		t.Error("non-API request reached upstream")
	}))
	defer upstream.Close()
	target, _ := url.Parse(upstream.URL)
	response := httptest.NewRecorder()
	apiProxy(target).ServeHTTP(response, httptest.NewRequest("GET", "/metrics", nil))
	if response.Code != 404 {
		t.Fatalf("got status %d", response.Code)
	}
}

func TestProxyFlushesBeforeGenerationFinishes(t *testing.T) {
	finish := make(chan struct{})
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path != "/v1/chat/completions" {
			t.Errorf("unexpected path %s", r.URL.Path)
		}
		w.Header().Set("Content-Type", "text/event-stream")
		fmt.Fprint(w, "data: first-token\n\n")
		w.(http.Flusher).Flush()
		<-finish
		fmt.Fprint(w, "data: [DONE]\n\n")
	}))
	defer upstream.Close()
	target, _ := url.Parse(upstream.URL)
	frontend := httptest.NewServer(apiProxy(target))
	defer frontend.Close()
	defer close(finish)
	client := &http.Client{Timeout: 2 * time.Second}
	response, err := client.Get(frontend.URL + "/v1/chat/completions")
	if err != nil {
		t.Fatal(err)
	}
	defer response.Body.Close()
	line, err := bufio.NewReader(response.Body).ReadString('\n')
	if err != nil {
		t.Fatal(err)
	}
	if line != "data: first-token\n" {
		t.Fatalf("unexpected streamed line %q", line)
	}
}

func TestWebRequiresCredentials(t *testing.T) {
	path := filepath.Join(t.TempDir(), "credentials.json")
	if err := os.WriteFile(path, []byte(`{"username":"opencode","password":"test-only-password"}`), 0600); err != nil {
		t.Fatal(err)
	}
	handler, err := authenticatedWebProxy(path)
	if err != nil {
		t.Fatal(err)
	}
	for _, wrongPassword := range []string{"", "wrong-password"} {
		request := httptest.NewRequest("GET", "/", nil)
		if wrongPassword != "" {
			request.SetBasicAuth("opencode", wrongPassword)
		}
		response := httptest.NewRecorder()
		handler.ServeHTTP(response, request)
		if response.Code != 401 {
			t.Fatalf("unauthenticated response status %d", response.Code)
		}
		if response.Header().Get("WWW-Authenticate") == "" {
			t.Fatal("missing authentication challenge")
		}
	}
}
