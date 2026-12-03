package main

import (
    "errors"
    "math"
)

const protectionSeconds int64 = 24*60*60

type reservationWindow struct { Start, End int64 }

func admissionWindow(start int64)(reservationWindow,error){
    if start<0 || start>math.MaxInt64-protectionSeconds{
        return reservationWindow{},errors.New("outside supported admission clock")
    }
    return reservationWindow{start,start+protectionSeconds},nil
}
func(w reservationWindow) contains(mark int64)bool{
    // Delayed observations can arrive with an older timestamp after a node restart.
    // An older reading does not end protection already promised to the merchant.
    return mark<w.End
}
