// Public wire reader and contact indexes for offline mission processing.
use fixedbitset::FixedBitSet;
use smallvec::SmallVec;
use std::io::{self, Read};
use std::str::SplitWhitespace;

#[derive(Debug)]
pub struct Window {
    pub kind: u8, pub bus: usize, pub target: usize,
    pub start: i32, pub end: i32, pub roll: i32, pub pitch: i32,
    pub energy_rate: i32, pub units: i32,
}
pub struct Mission {
    pub horizon: i32, pub stations: usize,
    pub fleet: Vec<[i32; 11]>, pub jobs: Vec<[i32; 4]>,
    pub windows: Vec<Window>, pub locked: Vec<usize>, pub cancelled: FixedBitSet,
}

fn integer(tokens: &mut SplitWhitespace<'_>) -> Result<i32, String> {
    tokens.next().ok_or("incomplete mission")?.parse().map_err(|_| "invalid integer".to_owned())
}
fn count(tokens: &mut SplitWhitespace<'_>, low: i32, high: i32) -> Result<usize, String> {
    let n=integer(tokens)?;
    if n<low || n>high {return Err("count outside mission format".into());}
    Ok(n as usize)
}
fn vector<const N: usize>(tokens: &mut SplitWhitespace<'_>) -> Result<[i32;N],String> {
    let mut values=[0;N]; for v in &mut values {*v=integer(tokens)?;} Ok(values)
}
impl Mission {
    pub fn read() -> Result<Self,String> {
        let mut text=String::new();
        io::stdin().read_to_string(&mut text).map_err(|e|e.to_string())?;
        let mut s=text.split_whitespace();
        if s.next()!=Some("ORBIT1"){return Err("invalid mission signature".into());}
        let horizon=count(&mut s,1,43200)? as i32;
        let stations=count(&mut s,1,18)?;
        let ns=count(&mut s,1,120)?; let nj=count(&mut s,1,4000)?;
        let nw=count(&mut s,0,500000)?;
        let nl=count(&mut s,0,nw as i32)?; let nc=count(&mut s,0,nw as i32)?;
        let mut fleet=Vec::with_capacity(ns);
        for _ in 0..ns{fleet.push(vector::<11>(&mut s)?);}
        let mut jobs=Vec::with_capacity(nj);
        for _ in 0..nj{jobs.push(vector::<4>(&mut s)?);}
        let mut windows=Vec::with_capacity(nw);
        for _ in 0..nw{
            let word=s.next().ok_or("missing contact")?;
            let targets=match word {"I"=>nj,"G"=>stations,"X"=>ns,_=>return Err("invalid contact kind".into())};
            let kind=word.as_bytes()[0]; let bus=count(&mut s,0,ns as i32-1)?;
            let target=count(&mut s,0,targets as i32-1)?;
            let [start,end,roll,pitch,energy_rate,units]=vector::<6>(&mut s)?;
            if start<0 || start>=end || end>horizon || kind==b'X' && target==bus{return Err("invalid contact".into());}
            windows.push(Window{kind,bus,target,start,end,roll,pitch,energy_rate,units});
        }
        let mut locked=Vec::with_capacity(nl);
        for _ in 0..nl{locked.push(count(&mut s,0,nw as i32-1)?);}
        let mut cancelled=FixedBitSet::with_capacity(nw);
        for _ in 0..nc{cancelled.insert(count(&mut s,0,nw as i32-1)?);}
        if s.next().is_some(){return Err("unexpected mission suffix".into());}
        Ok(Mission{horizon,stations,fleet,jobs,windows,locked,cancelled})
    }

    /// A relay occupies both endpoints. Retain source IDs after chronological sorting.
    pub fn active_contacts(&self) -> Vec<SmallVec<[usize;8]>> {
        let mut groups: Vec<SmallVec<[usize;8]>>=vec![SmallVec::new();self.fleet.len()];
        for (id,w) in self.windows.iter().enumerate(){
            if self.cancelled.contains(id){continue;}
            groups[w.bus].push(id);
            if w.kind==b'X'{groups[w.target].push(id);}
        }
        for ids in &mut groups {ids.sort_unstable_by_key(|&id| (self.windows[id].start,id));}
        groups
    }
}
