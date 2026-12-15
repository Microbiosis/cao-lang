/* Direct UA1 static type service. No executable, adapter, or CT1 envelope. */
#include <stddef.h>
#include <stdint.h>

enum ua_ct_status {
    CT_OK=0, CT_NOT_FOUND=1, CT_INVALID=2, CT_RANGE=3,
    CT_STATE=4, CT_TYPE=5, CT_TOO_LARGE=8
};

enum ct_operation {
    CT_DECLARE=1, CT_LITERAL=2, CT_ASSIGN=3, CT_CALL=4, CT_CONTRACT=5
};

enum ct_type {
    CT_U8=1, CT_U16=2, CT_I16=3, CT_BOOL=8
};

enum { CT_RECORD_SIZE=6, CT_SLOT_COUNT=8, CT_RECORD_END=0xa5,
       CT_MAX_BODY=65532 };

struct ct_slot { uint8_t type, initialized; };
struct ct_record { uint8_t op, slot, label, left, right; };
struct ct_signature { uint8_t param, result; };

static const struct ct_signature ct_signatures[]={
    {0,0}, {CT_U16,CT_U16}, {CT_I16,CT_BOOL},
    {CT_BOOL,CT_BOOL}, {CT_U8,CT_U8}
};

static int ct_known_type(uint8_t type)
{
    return type==CT_U8 || type==CT_U16 || type==CT_I16 || type==CT_BOOL;
}

static unsigned ct_read_slot(const struct ct_slot slots[], uint8_t slot)
{
    if(slot>=CT_SLOT_COUNT) return CT_RANGE;
    if(!slots[slot].type || !slots[slot].initialized) return CT_STATE;
    return CT_OK;
}

static unsigned ct_apply(struct ct_slot slots[], struct ct_record r)
{
    if(r.slot>=CT_SLOT_COUNT) return CT_RANGE;
    struct ct_slot *dst=&slots[r.slot];
    if(r.op!=CT_DECLARE && !dst->type) return CT_STATE;

    /* Sources are read before assignment, including when a source aliases dst. */
    if(r.op==CT_ASSIGN || r.op==CT_CALL){
        unsigned s=ct_read_slot(slots,r.left);
        if(s) return s;
        if(r.op==CT_CALL){
            s=ct_read_slot(slots,r.right);
            if(s) return s;
        }
    }
    switch(r.op){
    case CT_DECLARE:
        if(!ct_known_type(r.label)) return CT_TYPE;
        if(r.left || r.right) return CT_INVALID;
        if(dst->type) return CT_STATE;
        dst->type=r.label;
        return CT_OK;
    case CT_LITERAL:
        if(!ct_known_type(r.label) || dst->type!=r.label) return CT_TYPE;
        if((r.label==CT_U8 && r.right) ||
           (r.label==CT_BOOL && (r.right || r.left>1))) return CT_RANGE;
        break;
    case CT_ASSIGN:
        if(r.label || r.right) return CT_INVALID;
        if(dst->type!=slots[r.left].type) return CT_TYPE;
        break;
    case CT_CALL: {
        if(!r.label || r.label>=sizeof(ct_signatures)/sizeof(*ct_signatures))
            return CT_NOT_FOUND;
        const struct ct_signature sig=ct_signatures[r.label];
        if(slots[r.left].type!=sig.param || slots[r.right].type!=sig.param ||
           dst->type!=sig.result) return CT_TYPE;
        break;
    }
    case CT_CONTRACT:
        if(!ct_known_type(r.label)) return CT_TYPE;
        if(r.left || r.right) return CT_INVALID;
        if(!dst->initialized) return CT_STATE;
        return dst->type==r.label ? CT_OK : CT_TYPE;
    default:
        return CT_INVALID;
    }
    dst->initialized=1;
    return CT_OK;
}

unsigned ua_ct(uint16_t method, const uint8_t *p, size_t n,
               uint8_t **out, size_t *z)
{
    *out=NULL;
    *z=0;
    if(method!=1) return CT_NOT_FOUND;
    if(n>CT_MAX_BODY) return CT_TOO_LARGE;
    if(n%CT_RECORD_SIZE || (!p && n)) return CT_INVALID;

    /* UA1 validates all record boundaries before consulting the CT type state. */
    for(size_t i=0; i<n; i+=CT_RECORD_SIZE)
        if(p[i]<CT_DECLARE || p[i]>CT_CONTRACT ||
           p[i+CT_RECORD_SIZE-1]!=CT_RECORD_END)
            return CT_INVALID;

    struct ct_slot slots[CT_SLOT_COUNT]={{0}};
    for(size_t i=0; i<n; i+=CT_RECORD_SIZE){
        const struct ct_record r={p[i],p[i+1],p[i+2],p[i+3],p[i+4]};
        unsigned s=ct_apply(slots,r);
        if(s) return s;
    }
    return CT_OK;
}
