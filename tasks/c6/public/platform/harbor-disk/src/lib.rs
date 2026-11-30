//! Single-directory byte storage for the appliance. File and directory sync are independent.
use serde_json::{Value,json};
use std::{fs,io::{self,BufRead,BufReader,Read,Seek,SeekFrom,Write},os::unix::net::UnixStream,path::{Path,PathBuf}};

pub struct Disk { root:PathBuf, socket:Option<String> }

impl Disk {
    pub fn open(root:&Path) -> io::Result<Self> {
        let socket=std::env::var("HARBOR_DEVICE").ok();
        if socket.is_none() {fs::create_dir_all(root)?;}
        Ok(Self{root:root.to_owned(),socket})
    }
    fn call(&self, op:&str, args:Value)->io::Result<Value>{
        let mut sock=UnixStream::connect(self.socket.as_ref().unwrap())?;
        writeln!(sock,"{}",json!({"op":op,"args":args}))?;
        let mut s=String::new();
        BufReader::new(sock).read_line(&mut s)?;
        let response:Value=serde_json::from_str(&s)?;
        if let Some(error)=response.get("error"){return Err(io::Error::other(error.to_string()));}
        Ok(response["result"].clone())
    }
    fn path(&self,name:&str)->io::Result<PathBuf>{
        if Path::new(name).file_name().and_then(|s|s.to_str()) != Some(name) {
            return Err(io::Error::other("expected one file name"));
        }
        Ok(self.root.join(name))
    }
    pub fn list(&self)->io::Result<Vec<String>>{
        if self.socket.is_some(){return Ok(serde_json::from_value(self.call("list",json!([]))?)?);}
        let mut names=Vec::new();
        for entry in fs::read_dir(&self.root)?{names.push(entry?.file_name().to_string_lossy().into_owned());}
        names.sort(); Ok(names)
    }
    pub fn create(&self,name:&str)->io::Result<()>{
        if self.socket.is_some(){self.call("create",json!([name]))?;}else{fs::File::create_new(self.path(name)?)?;}
        Ok(())
    }
    pub fn len(&self,name:&str)->io::Result<u64>{
        if self.socket.is_some(){return Ok(serde_json::from_value(self.call("len",json!([name]))?)?);}
        Ok(fs::metadata(self.path(name)?)?.len())
    }
    pub fn read(&self,name:&str,offset:u64,count:usize)->io::Result<Vec<u8>>{
        if self.socket.is_some(){return Ok(serde_json::from_value(self.call("read",json!([name,offset,count]))?)?);}
        let mut f=fs::File::open(self.path(name)?)?;
        f.seek(SeekFrom::Start(offset))?;
        let mut bytes=Vec::new(); f.take(count as u64).read_to_end(&mut bytes)?; Ok(bytes)
    }
    pub fn write(&self,name:&str,offset:u64,data:&[u8])->io::Result<()>{
        if self.socket.is_some(){self.call("write",json!([name,offset,data]))?;}else{
            let mut f=fs::OpenOptions::new().write(true).open(self.path(name)?)?;
            f.seek(SeekFrom::Start(offset))?; f.write_all(data)?;
        } Ok(())
    }
    pub fn truncate(&self,name:&str,size:u64)->io::Result<()>{
        if self.socket.is_some(){self.call("truncate",json!([name,size]))?;}else{fs::OpenOptions::new().write(true).open(self.path(name)?)?.set_len(size)?;} Ok(())
    }
    pub fn sync_file(&self,name:&str)->io::Result<()>{
        if self.socket.is_some(){self.call("sync_file",json!([name]))?;}else{fs::File::open(self.path(name)?)?.sync_all()?;} Ok(())
    }
    pub fn sync_directory(&self)->io::Result<()>{
        if self.socket.is_some(){self.call("sync_directory",json!([]))?;}else{fs::File::open(&self.root)?.sync_all()?;} Ok(())
    }
    pub fn rename(&self,old:&str,new:&str)->io::Result<()>{
        if self.socket.is_some(){self.call("rename",json!([old,new]))?;}else{fs::rename(self.path(old)?,self.path(new)?)?;} Ok(())
    }
    pub fn unlink(&self,name:&str)->io::Result<()>{
        if self.socket.is_some(){self.call("unlink",json!([name]))?;}else{fs::remove_file(self.path(name)?)?;} Ok(())
    }
}
