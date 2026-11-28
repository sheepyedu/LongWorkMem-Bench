def duty_main(src,dest):
    from .verdict import duty_action
    with database() as store:
        result=duty_action(store,read(src))
        save(dest,result)
