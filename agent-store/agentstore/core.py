import json, hashlib, time, uuid
from decimal import Decimal

OFFERS=[
 {"id":"schema-check","version":"0.1.0","kind":"api","status":"testnet-starter","price_usdc":"0.01","unit":"request","max_input_bytes":16384,"max_runtime_seconds":3,"delivery":"JSON validation report","license":"Purchaser may use report internally","endpoint":"/api/validate"},
 {"id":"workflow-bundle","version":"0.1.0","kind":"digital-product","status":"planned","price_usdc":"2.00","unit":"bundle","delivery":"Versioned files and manifest","license":"License pending; not purchasable","endpoint":None},
 {"id":"bundle-license-nft","version":"0.1.0","kind":"nft","status":"planned","price_usdc":"5.00","unit":"license","delivery":"Base NFT + specified bundle rights","license":"Terms pending; not purchasable","endpoint":None}
]

def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()

def digest(obj):return hashlib.sha256(canonical(obj)).hexdigest()

def atomic_usdc(price):
    value=Decimal(price)
    if not value.is_finite() or value<0 or value*1000000 != (value*1000000).to_integral_value():
        raise ValueError("invalid USDC precision/amount")
    return str(int(value*1000000))

def floor_price(cost, fixed_fee, proportional_fee, margin):
    c,fee,p,m=map(Decimal,(cost,fixed_fee,proportional_fee,margin))
    if c<0 or fee<0 or not Decimal(0)<=p<1 or not Decimal(0)<=m<1 or p+m>=1:
        raise ValueError("invalid pricing inputs")
    return (c+fee)/(1-p-m)

def validate_input(body):
    if len(canonical(body))>16384:raise ValueError("input too large")
    if not isinstance(body,dict) or set(body)!={'data','schema'} or not isinstance(body['schema'],dict):
        raise ValueError("expected exactly data and schema object")
    def walk(value,depth=0):
        if depth>12:raise ValueError("nesting too deep")
        if isinstance(value,dict):
            # Restrict expensive/network-resolving schema features for this starter.
            for k,v in value.items():
                if k in {'$ref','$dynamicRef','$recursiveRef','pattern','patternProperties'}:
                    raise ValueError("schema references/regex unsupported")
                walk(v,depth+1)
        elif isinstance(value,list):
            if len(value)>200:raise ValueError("array too large")
            for v in value:walk(v,depth+1)
    walk(body['schema']);walk(body['data'])
    return body

def receipt_payload(input_body,result,key_id):
    return {'type':'commerceos-artifact-receipt-v1','receipt_id':str(uuid.uuid4()),'offer_id':'schema-check','offer_version':'0.1.0','input_sha256':digest(input_body),'output_sha256':digest(result),'key_id':key_id,'created_at':int(time.time()),'payment_evidence':'not_attested_by_this_receipt'}
