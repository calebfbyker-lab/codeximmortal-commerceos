import argparse,json
from agentstore.trust import verify
p=argparse.ArgumentParser();p.add_argument('response');p.add_argument('--trusted-key',required=True)
a=p.parse_args();data=json.load(open(a.response))
verify(data['receipt'],data['result'],a.trusted_key)
print('Publisher signature and output hash valid; settlement and quality require independent checks.')
