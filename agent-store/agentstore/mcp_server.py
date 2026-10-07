import os
from mcp.server.fastmcp import FastMCP
from .core import OFFERS

mcp=FastMCP('CommerceOS discovery',host='127.0.0.1',port=4022,stateless_http=True,json_response=True)
@mcp.tool()
def list_offers()->dict:
    """List offers and availability. Discovery is free; tools do not authorize purchases."""
    return {'offers':OFFERS,'mode':'discovery-only'}

@mcp.tool()
def get_purchase_instructions(offer_id:str)->dict:
    """Return HTTP payment endpoint. Buyer must authorize spend using an x402 client."""
    offer=next((x for x in OFFERS if x['id']==offer_id),None)
    if offer is None:raise ValueError('unknown offer')
    origin=os.getenv('PUBLIC_ORIGIN','http://127.0.0.1:4021').rstrip('/')
    return {'offer':offer,'url':origin+offer['endpoint'] if offer['endpoint'] else None,'protocol':'x402 HTTP v2','network':'eip155:84532','no_payment_executed':True}

@mcp.resource('commerceos://catalog')
def catalog()->dict:return {'offers':OFFERS}

if __name__=='__main__':mcp.run(transport='streamable-http')
