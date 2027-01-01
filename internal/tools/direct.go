package tools

import (
	"fmt"
	"io"
	"net/http"
	"strings"
	"time"
)

// directFetch does an http_request in this process instead of the jail. The jail's network namespace
// carries traffic out through pasta and has no resolver of its own, so a host it cannot look up fails
// there with curl's exit code 6 while the app itself reaches it. The caller has already checked the
// scope and the scheme; this only performs the request and writes curl -i's shape.
func directFetch(method, u, body string) (string, int) {
	var rdr io.Reader
	if body != "" {
		rdr = strings.NewReader(body)
	}
	req, err := http.NewRequest(method, u, rdr)
	if err != nil {
		return fmt.Sprintf("(direct fetch: %v)", err), 3
	}
	if body != "" {
		req.Header.Set("Content-Type", "application/x-www-form-urlencoded")
	}
	req.Header.Set("User-Agent", "Mozilla/5.0 osm")
	c := &http.Client{
		Timeout:       20 * time.Second,
		CheckRedirect: func(*http.Request, []*http.Request) error { return http.ErrUseLastResponse }, // curl without -L
	}
	resp, err := c.Do(req)
	if err != nil {
		return fmt.Sprintf("(direct fetch: %v)", err), 6
	}
	defer resp.Body.Close()
	data, _ := io.ReadAll(io.LimitReader(resp.Body, 8<<20))
	var sb strings.Builder
	fmt.Fprintf(&sb, "HTTP/%d.%d %s\r\n", resp.ProtoMajor, resp.ProtoMinor, resp.Status)
	for k, vs := range resp.Header {
		for _, v := range vs {
			sb.WriteString(k + ": " + v + "\r\n")
		}
	}
	sb.WriteString("\r\n")
	sb.Write(data)
	return sb.String(), 0
}
