package main

import (
	"context"
	"github.com/coder/websocket"
	"net/http"
	"net/http/httptest"
	"net/url"
	"strings"
	"testing"
	"time"
)

func TestDeepSeekPreservesNativeAuthAndTrust(t *testing.T) {
	const host = "pitt-qwen-svs64.tail079ecc.ts.net:3080"
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Host != host || r.Header.Get("Origin") != "http://"+host {
			t.Error("lost trust headers")
		}
		if r.Header.Get("Cookie") != "native=test-cookie" {
			w.WriteHeader(401)
			return
		}
		w.Header().Set("Set-Cookie", "native=renewed; HttpOnly")
		w.WriteHeader(200)
	}))
	defer upstream.Close()
	target, _ := url.Parse(upstream.URL)
	for _, auth := range []bool{false, true} {
		req := httptest.NewRequest("GET", "http://"+host+"/", nil)
		req.Header.Set("Origin", "http://"+host)
		if auth {
			req.Header.Set("Cookie", "native=test-cookie")
		}
		out := httptest.NewRecorder()
		deepseekProxy(target).ServeHTTP(out, req)
		want := 401
		if auth {
			want = 200
		}
		if out.Code != want {
			t.Fatalf("status %d, want %d", out.Code, want)
		}
		if auth && out.Header().Get("Set-Cookie") == "" {
			t.Fatal("lost native cookie")
		}
	}
}

func TestDeepSeekWebSocketRoundTrip(t *testing.T) {
	upstream := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("Cookie") != "native=test-cookie" {
			w.WriteHeader(401)
			return
		}
		c, err := websocket.Accept(w, r, nil)
		if err != nil {
			t.Error(err)
			return
		}
		defer c.CloseNow()
		ctx, cancel := context.WithTimeout(r.Context(), 3*time.Second)
		defer cancel()
		kind, data, err := c.Read(ctx)
		if err != nil {
			t.Error(err)
			return
		}
		if err = c.Write(ctx, kind, data); err != nil {
			t.Error(err)
		}
	}))
	defer upstream.Close()
	target, _ := url.Parse(upstream.URL)
	proxy := httptest.NewServer(deepseekProxy(target))
	defer proxy.Close()
	ctx, cancel := context.WithTimeout(context.Background(), 3*time.Second)
	defer cancel()
	c, _, err := websocket.Dial(ctx, "ws"+strings.TrimPrefix(proxy.URL, "http")+"/api/remote.mux", &websocket.DialOptions{HTTPHeader: http.Header{"Cookie": []string{"native=test-cookie"}}})
	if err != nil {
		t.Fatal(err)
	}
	defer c.CloseNow()
	if err = c.Write(ctx, websocket.MessageText, []byte("test-frame")); err != nil {
		t.Fatal(err)
	}
	_, data, err := c.Read(ctx)
	if err != nil || string(data) != "test-frame" {
		t.Fatalf("round trip: %q %v", data, err)
	}
}
