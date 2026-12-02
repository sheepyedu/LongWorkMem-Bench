"""Dedicated offline PostgreSQL for public upstream CI. No network or grader tables."""
import subprocess
import time
import uuid


class TestDatabase:
    def __init__(self):
        self.name="saleor-ci-"+uuid.uuid4().hex[:12]
        self.volume=self.name+"-socket"
    def __enter__(self):
        run=lambda *a:subprocess.run(["docker",*a],check=True,stdout=subprocess.DEVNULL)
        run("volume","create",self.volume)
        try:
            run("run","-d","--name",self.name,"--network","none","--cpus","1","--memory","512m",
                "--memory-swap","512m","--pids-limit","100",
                "-e","POSTGRES_USER=saleor","-e","POSTGRES_DB=saleor","-e","POSTGRES_HOST_AUTH_METHOD=trust",
                "-v",self.volume+":/var/run/postgresql","postgres:15-alpine","-c","listen_addresses=",
                "-c","unix_socket_permissions=0777")
            for _ in range(120):
                rc=subprocess.run(["docker","exec",self.name,"pg_isready","-q","-U","saleor"],capture_output=True)
                if rc.returncode==0:
                    # pg_isready can observe the temporary initdb server. Require final PID 1 postgres.
                    cmd=subprocess.check_output(["docker","exec",self.name,"cat","/proc/1/comm"]).strip()
                    if cmd==b"postgres":return self
                time.sleep(.25)
            raise RuntimeError("public CI database did not reach ready state")
        except BaseException:self.__exit__(None,None,None);raise
    def __exit__(self,*exc):
        subprocess.run(["docker","rm","-fv",self.name],capture_output=True)
        subprocess.run(["docker","volume","rm",self.volume],capture_output=True)
