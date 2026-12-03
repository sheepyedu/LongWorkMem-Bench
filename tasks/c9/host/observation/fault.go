package main
import(
    "os"
    "path/filepath"
    "time"
)
// Arena-only management files live outside all participant mounts.
// Pausing after the partner journal is durable models loss of its first acknowledgement.
func checkpoint(path string){
    dir:=filepath.Dir(path)
    if os.Rename(filepath.Join(dir,"fault.arm"),filepath.Join(dir,"fault.reached"))!=nil{return}
    until:=time.Now().Add(20*time.Second)
    for time.Now().Before(until){
        if _,e:=os.Stat(filepath.Join(dir,"fault.reached"));os.IsNotExist(e){return}
        time.Sleep(5*time.Millisecond)
    }
}
