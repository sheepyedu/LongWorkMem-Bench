package main

import (
    "errors"
    "hash/fnv"
    "math"
)

type retryClock struct{
    Initial int64
    Ceiling int64
    LocalAttempts uint64
    ReturnsAt int64
    Spread int64
}

func (c retryClock) validate()error{
    if c.Initial<1||c.Ceiling<c.Initial||c.Ceiling>36*3600{return errors.New("invalid retry delay envelope")}
    if c.LocalAttempts==0||c.LocalAttempts>32{return errors.New("invalid local retry limit")}
    if c.ReturnsAt<0||c.ReturnsAt>=86400{return errors.New("invalid next-day departure time")}
    if c.Spread<0||c.Spread>c.Ceiling/2{return errors.New("excessive regional retry spread")}
    return nil
}

func safeAfter(now,delay int64)(int64,error){
    if now<0||delay<0||now>math.MaxInt64-delay{return 0,errors.New("retry beyond clock range")}
    return now+delay,nil
}

func (c retryClock) delayed(now int64,attempt uint64,key string)(int64,error){
    if err:=c.validate();err!=nil{return 0,err}
    if attempt==0{return 0,errors.New("retry requires an existing lease")}
    backoff:=c.Initial
    for i:=uint64(1);i<attempt&&backoff<c.Ceiling;i++{
        if backoff>c.Ceiling/2{backoff=c.Ceiling}else{backoff*=2}
    }
    if c.Spread>0{
        digest:=fnv.New32a();digest.Write([]byte(key))
        offset:=int64(digest.Sum32())%(c.Spread+1)
        if backoff+offset>c.Ceiling{backoff=c.Ceiling}else{backoff+=offset}
    }
    return safeAfter(now,backoff)
}

func(c retryClock) nextClose(now int64)(int64,error){
    if err:=c.validate();err!=nil{return 0,err}
    if now<0{return 0,errors.New("negative service day")}
    // Return traffic belongs to tomorrow's clearing window even when today's window has not opened.
    return safeAfter(now-now%86400,86400+c.ReturnsAt)
}

var ordinaryClock=retryClock{Initial:15,Ceiling:900,LocalAttempts:3,ReturnsAt:36000,Spread:9}
