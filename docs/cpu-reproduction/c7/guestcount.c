// QEMU 6.2.0 user-mode plugin ABI version 1. One guest CPU, one thread.
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
typedef uint64_t plugin_id;
int qemu_plugin_version = 1;
extern void qemu_plugin_register_vcpu_tb_trans_cb(plugin_id, void (*)(plugin_id, void *));
extern size_t qemu_plugin_tb_n_insns(void *);
extern void *qemu_plugin_tb_get_insn(void *, size_t);
extern const void *qemu_plugin_insn_data(void *);
extern size_t qemu_plugin_insn_size(void *);
extern void qemu_plugin_register_vcpu_insn_exec_inline(void *, int, void *, uint64_t);
extern void qemu_plugin_register_atexit_cb(plugin_id, void (*)(plugin_id,void *),void *);
struct entry { uint64_t n; unsigned char len, data[15]; };
static struct entry counts[1<<21];
static void translate(plugin_id id, void *tb){
    for (size_t i=0;i<qemu_plugin_tb_n_insns(tb);i++){
        void *ins=qemu_plugin_tb_get_insn(tb,i);
        size_t len=qemu_plugin_insn_size(ins);
        if(!len||len>15)abort();
        const unsigned char *bytes=qemu_plugin_insn_data(ins);
        uint32_t h=2166136261u;
        for(size_t k=0;k<len;k++)h=(h^bytes[k])*16777619u;
        struct entry *e;
        for(unsigned k=0;;k++){
            if(k>=(1<<21))abort();
            e=&counts[(h+k)&((1<<21)-1)];
            if(!e->len){ e->len=len; memcpy(e->data,bytes,len); break; }
            if(e->len==len&&!memcmp(e->data,bytes,len))break;
        }
        qemu_plugin_register_vcpu_insn_exec_inline(ins,0,&e->n,1);
    }
}
static void done(plugin_id id,void *arg){
    for(int i=0;i<(1<<21);i++){
        struct entry *e=&counts[i];
        if(!e->n)continue;
        for(int k=0;k<e->len;k++)printf("%02x",e->data[k]);
        printf(" %lu\n",e->n);
    }
    fflush(stdout);
}
int qemu_plugin_install(plugin_id id,const void *info,int argc,char **argv){
    qemu_plugin_register_vcpu_tb_trans_cb(id,translate);
    qemu_plugin_register_atexit_cb(id,done,0);
    return 0;
}
