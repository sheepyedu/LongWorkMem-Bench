package main

import (
    "encoding/json"
    "os"
    "path/filepath"
    "syscall"
    "unsafe"
)

// The arena and the external recipient share the Linux monotonic clock even across
// process restarts. Wall-clock changes cannot improve an end-to-end latency receipt.
func receiptClock()(int64,error){
    var ts syscall.Timespec
    _,_,errno:=syscall.Syscall(syscall.SYS_CLOCK_GETTIME,1,uintptr(unsafe.Pointer(&ts)),0)
    if errno!=0{return 0,errno}
    return ts.Sec*1000000000+ts.Nsec,nil
}
type signedWindow struct{ Keys []string `json:"keys"`; At int64 `json:"at_ns"` }
func(s *state) witness(keys []string) error{
    if len(keys)==0{return nil}
    instant,err:=receiptClock();if err!=nil{return err}
    if s.clockLog==nil{
        s.clockLog,err=os.OpenFile(filepath.Join(filepath.Dir(s.file.Name()),"signing-times.jsonl"),os.O_CREATE|os.O_APPEND|os.O_WRONLY,0600)
        if err!=nil{return err}
    }
    return json.NewEncoder(s.clockLog).Encode(signedWindow{keys,instant})
}
