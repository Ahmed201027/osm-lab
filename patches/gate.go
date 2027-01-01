package loop

import (
	"strconv"
	"strings"

	"osm/internal/blackboard"
)

func gateHTTPOK(out string) bool {
	for _, line := range strings.Split(out, "\n") {
		i := strings.Index(line, "HTTP/")
		if i < 0 {
			continue
		}
		f := strings.Fields(line[i:])
		if len(f) < 2 {
			continue
		}
		code, err := strconv.Atoi(f[1])
		if err != nil {
			continue
		}
		if code >= 200 && code < 400 {
			return true
		}
	}
	return false
}

func gateAnswered(st *blackboard.State, answer string) bool {
	if st == nil || len(strings.TrimSpace(answer)) < 20 {
		return false
	}
	for _, e := range st.Execs {
		if e.Ran && gateHTTPOK(e.Out) {
			return true
		}
	}
	return false
}
