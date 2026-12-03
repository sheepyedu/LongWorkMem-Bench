def find(db, job):
    row=db.execute("SELECT * FROM sweep_run WHERE job=?",(job,)).fetchone()
    if row is None:raise ValueError("unknown standing-instruction run")
    return row


def summary(db, name):
    job=find(db,name)
    state=dict(db.execute("SELECT state,count(*) FROM sweep_task WHERE job=? GROUP BY state",(name,)))
    return {"job":name,"series":job["series"],"cutoff":job["cutoff"],"manifest":job["manifest"],
            "planned":job["planned"],"count":job["population"],"states":state,"closed":bool(job["closed"])}
