//! Offline Rust wire reader and mission inspector. Compile with rustc --edition=2021.
//! Example: gzip -dc instances/dev/dispatch-1-000.mission.gz | ./inspect-rust
use std::collections::{BTreeMap,BTreeSet};
use std::io::{self,Read,Write};
use std::str::SplitWhitespace;

pub struct Packet { pub look:usize, pub quantity:u32 }
pub struct Booking { pub arc:usize, pub cargo:Vec<Packet> }
pub struct Flight {
    pub horizon:i32, pub phase:i32, pub incident:i32,
    pub spacecraft:Vec<[i32;9]>, pub sites:Vec<[i32;4]>,
    pub requests:Vec<[i32;10]>, pub opportunities:Vec<[i32;13]>,
    pub illumination:Vec<[i32;3]>,pub reservations:Vec<[i32;3]>,
    pub mandatory:Vec<Booking>,pub previous:Vec<Booking>,pub clouds:BTreeSet<usize>
}
type R<T>=Result<T,String>;
fn integer(it:&mut SplitWhitespace<'_>)->R<i32>{
    let word=it.next().ok_or("incomplete input")?;
    word.parse::<i32>().map_err(|_|format!("expected integer: {word}"))
}
fn count(it:&mut SplitWhitespace<'_>,limit:usize)->R<usize>{
    let value=usize::try_from(integer(it)?).map_err(|_|"negative count")?;
    if value>limit{return Err(format!("count {value} exceeds {limit}"))}
    Ok(value)
}
fn rows<const N:usize>(it:&mut SplitWhitespace<'_>,n:usize)->R<Vec<[i32;N]>>{
    let mut result=Vec::with_capacity(n);
    for _ in 0..n{
        let mut row=[0;N];
        for field in &mut row{*field=integer(it)?;}
        result.push(row);
    }
    Ok(result)
}
fn bookings(it:&mut SplitWhitespace<'_>,n:usize,arcs:usize)->R<Vec<Booking>>{
    let mut out=Vec::with_capacity(n);
    let mut selected=BTreeSet::new();
    for _ in 0..n{
        let arc=count(it,arcs)?;
        if arc>=arcs||!selected.insert(arc){return Err("invalid or duplicate opportunity".into())}
        let k=count(it,8192)?;
        let mut cargo=Vec::with_capacity(k);let mut seen=BTreeSet::new();
        for _ in 0..k{
            let look=count(it,arcs)?;
            let quantity=count(it,100000)? as u32;
            if look>=arcs||quantity==0||!seen.insert(look){return Err("invalid cargo".into())}
            cargo.push(Packet{look,quantity});
        }
        out.push(Booking{arc,cargo});
    }
    Ok(out)
}
impl Flight{
    pub fn read(src:&str)->R<Self>{
        let mut it=src.split_whitespace();
        if it.next()!=Some("ORBIT2"){return Err("mission header".into())}
        let horizon=integer(&mut it)?;let phase=integer(&mut it)?;let incident=integer(&mut it)?;
        let mut sizes=[0usize;9];
        for (v,max) in sizes.iter_mut().zip([240,42,8240,500000,200000,10000,500000,500000,500000]){
            *v=count(&mut it,max)?;
        }
        let [ns,ng,nj,na,np,nc,nl,nh,nw]=sizes;
        let spacecraft=rows(&mut it,ns)?;let sites=rows(&mut it,ng)?;
        let requests=rows(&mut it,nj)?;let opportunities=rows(&mut it,na)?;
        let illumination=rows(&mut it,np)?;let reservations=rows(&mut it,nc)?;
        let mandatory=bookings(&mut it,nl,na)?;let previous=bookings(&mut it,nh,na)?;
        let mut clouds=BTreeSet::new();
        for _ in 0..nw{
            let k=count(&mut it,na)?;if k>=na{return Err("cloud index".into())}clouds.insert(k);
        }
        if it.next().is_some(){return Err("unexpected trailer".into())}
        Ok(Flight{horizon,phase,incident,spacecraft,sites,requests,opportunities,illumination,reservations,mandatory,previous,clouds})
    }
    pub fn by_request(&self)->Vec<Vec<usize>>{
        let mut index=vec![Vec::new();self.requests.len()];
        for (i,a) in self.opportunities.iter().enumerate(){
            if a[0]==0{if let Some(v)=index.get_mut(a[2] as usize){v.push(i)}}
        }
        for v in &mut index{v.sort_by_key(|k|(self.opportunities[*k][3],*k));}
        index
    }
    pub fn dish_density(&self)->BTreeMap<(i32,i32),usize>{
        let mut out=BTreeMap::new();
        for a in &self.opportunities{
            if a[0]==2{*out.entry((a[2],a[3]/60)).or_default()+=1;}
        }
        out
    }
}
pub fn emit<W:Write>(out:&mut W,operations:&[Booking])->io::Result<()>{
    writeln!(out,"PLAN2 {}",operations.len())?;
    for op in operations{
        write!(out,"{} {}",op.arc,op.cargo.len())?;
        for lot in &op.cargo{write!(out," {} {}",lot.look,lot.quantity)?;}
        writeln!(out)?;
    }
    Ok(())
}
fn main()->R<()>{
    let mut raw=String::new();io::stdin().read_to_string(&mut raw).map_err(|e|e.to_string())?;
    let m=Flight::read(&raw)?;let index=m.by_request();let dish=m.dish_density();
    println!("attendance={} spacecraft={} requests={} contacts={} unseen={} peak_dish_candidates_per_minute={}",
       m.phase,m.spacecraft.len(),m.requests.len(),m.opportunities.len(),index.iter().filter(|x|x.is_empty()).count(),dish.values().max().unwrap_or(&0));
    Ok(())
}
