package main

import("errors";"math")

type leasePolicy struct {
    Partition string
    Now int64
    Duration int64
    Max int
}

func(p leasePolicy) validate()error{
    if p.Partition==""{return errors.New("a carrier partition is required")}
    if p.Now<0||p.Duration<1||p.Duration>3600{return errors.New("invalid lease time")}
    if p.Now>math.MaxInt64-p.Duration{return errors.New("lease expiry exceeds calendar")}
    if p.Max<1||p.Max>1024{return errors.New("invalid carrier batch size")}
    return nil
}
