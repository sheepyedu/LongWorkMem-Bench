package main

import (
    "encoding/json"
    "errors"
    "net/http"
    "os"
    "path/filepath"
)

// The external signer invokes this after committing a voucher and before writing
// the HTTP response. Only the trusted controller can arm a particular trial.
func (s *state) interceptReply(w http.ResponseWriter, signed, repeated []string) (bool, error) {
    dir := filepath.Dir(s.file.Name())
    armed := filepath.Join(dir, "reply.armed")
    dropped := filepath.Join(dir, "reply.dropped")
    if err := os.Remove(armed); err == nil {
        conn, _, err := http.NewResponseController(w).Hijack()
        if err != nil { return false, err }
        defer conn.Close()
        raw, err := json.Marshal(signed)
        if err != nil { return true, err }
        return true, os.WriteFile(dropped, raw, 0600)
    } else if !errors.Is(err, os.ErrNotExist) {
        return false, err
    }
    if len(repeated) == 0 { return false, nil }
    raw, err := os.ReadFile(dropped)
    if errors.Is(err, os.ErrNotExist) { return false, nil }
    if err != nil { return false, err }
    var original []string
    if err := json.Unmarshal(raw, &original); err != nil { return false, err }
    wanted := make(map[string]bool, len(original))
    for _, id := range original { wanted[id] = true }
    matching := []string{}
    for _, id := range repeated {
        if wanted[id] { matching = append(matching,id) }
    }
    if len(matching) > 0 {
        data, err := json.Marshal(matching)
        if err != nil { return false, err }
        return false, os.WriteFile(filepath.Join(dir,"reply.recovered"),data,0600)
    }
    return false, nil
}
