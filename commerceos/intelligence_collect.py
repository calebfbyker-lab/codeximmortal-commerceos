import argparse,os
from pathlib import Path
from .intelligence import Store,X402Adapter
from .intelligence_engine import RPC

def main():
    p=argparse.ArgumentParser();p.add_argument('--export',required=True);p.add_argument('--signature',required=True);a=p.parse_args()
    raw=Path(a.export).read_bytes()
    adapter=X402Adapter(bytes.fromhex(os.environ['COMMERCEOS_EXPORT_HMAC_KEY_HEX']))
    digest,good,bad=adapter.collect(raw,Path(a.signature).read_text().strip(),RPC(os.environ['COMMERCEOS_BASE_READ_RPC_URL']))
    db=Store(os.environ['COMMERCEOS_INTELLIGENCE_DB']);db.migrate();print(db.save(digest,good,bad))
if __name__=='__main__':main()
