package tools

import (
	"net/url"
	"regexp"
	"strings"
)

var (
	pageTitle = regexp.MustCompile(`(?is)<title[^>]*>(.*?)</title>`)
	pageH1    = regexp.MustCompile(`(?is)<h1[^>]*>(.*?)</h1>`)
	pageMeta  = regexp.MustCompile(`(?is)<meta[^>]+>`)
	pageDesc  = regexp.MustCompile(`(?i)(?:name|property)\s*=\s*["']?(?:description|og:description)`)
	pageCont  = regexp.MustCompile(`(?is)content\s*=\s*(?:"([^"]*)"|'([^']*)')`)
	pageDrop  = regexp.MustCompile(`(?is)<(?:script|style|noscript|svg|head)[^>]*>.*?</(?:script|style|noscript|svg|head)>`)
	pageTags  = regexp.MustCompile(`(?s)<[^>]*>`)
	pageSpace = regexp.MustCompile(`[\s\x{00a0}]+`)
	pageEnt   = strings.NewReplacer("&amp;", "&", "&lt;", "<", "&gt;", ">", "&quot;", "\"", "&#39;", "'", "&apos;", "'", "&nbsp;", " ")
)

// pageSummary builds a short readable summary of an HTML page: title, description, first h1 and the
// first 1500 characters of visible text, plus the headers that change behaviour. It is computed from
// the full response before the tool output is capped, and the caller puts it first, so a huge page
// never hides it.
func pageSummary(out, whole string) string {
	src := out
	if src == "" {
		src = whole
	}
	head, body, ok := splitResponse(src)
	if !ok {
		return ""
	}
	html, keep := false, []string{}
	for _, line := range strings.Split(head, "\n") {
		l := strings.ToLower(strings.TrimSpace(line))
		if strings.HasPrefix(l, "content-type:") {
			html = strings.Contains(l, "html")
		}
		if strings.HasPrefix(l, "content-type:") || strings.HasPrefix(l, "location:") {
			keep = append(keep, strings.TrimSpace(line))
		}
	}
	if !html {
		return ""
	}
	var b strings.Builder
	b.WriteString("--- page summary ---\n")
	for _, h := range keep {
		b.WriteString(h + "\n")
	}
	if m := pageTitle.FindStringSubmatch(body); m != nil {
		if t := pageClean(m[1]); t != "" {
			b.WriteString("title: " + t + "\n")
		}
	}
	for _, tag := range pageMeta.FindAllString(body, -1) {
		if !pageDesc.MatchString(tag) {
			continue
		}
		if m := pageCont.FindStringSubmatch(tag); m != nil {
			if d := pageClean(m[1] + m[2]); d != "" {
				b.WriteString("description: " + d + "\n")
			}
		}
		break
	}
	if m := pageH1.FindStringSubmatch(body); m != nil {
		if h := pageClean(m[1]); h != "" {
			b.WriteString("h1: " + h + "\n")
		}
	}
	txt := pageVisible(body)
	if r := []rune(txt); len(r) > 1500 {
		txt = string(r[:1500]) + "..."
	}
	if txt != "" {
		b.WriteString("text: " + txt + "\n")
	}
	b.WriteString("--- end summary ---\n\n")
	return b.String()
}

// splitResponse splits curl -i output into the last header block and the body.
func splitResponse(s string) (head, body string, ok bool) {
	s = strings.ReplaceAll(s, "\r\n", "\n")
	i := strings.Index(s, "\n\n")
	if i < 0 {
		return "", "", false
	}
	head, body = s[:i], s[i+2:]
	for strings.HasPrefix(body, "HTTP/") {
		j := strings.Index(body, "\n\n")
		if j < 0 {
			break
		}
		head, body = body[:j], body[j+2:]
	}
	return head, body, true
}

// pageClean strips tags, unescapes entities and, when a title arrived percent-encoded, decodes it.
func pageClean(s string) string {
	s = pageTags.ReplaceAllString(s, " ")
	s = pageEnt.Replace(s)
	s = strings.TrimSpace(pageSpace.ReplaceAllString(s, " "))
	if strings.Contains(s, "%") {
		if u, err := url.PathUnescape(s); err == nil && u != s {
			s = strings.TrimSpace(pageSpace.ReplaceAllString(pageEnt.Replace(u), " "))
		}
	}
	return s
}

func pageVisible(body string) string {
	body = pageDrop.ReplaceAllString(body, " ")
	return pageClean(body)
}
