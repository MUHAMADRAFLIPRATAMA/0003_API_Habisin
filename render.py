import base64,zlib,urllib.request
s=base64.b64decode("QHN0YXJ0dW1sCmxlZnQgdG8gcmlnaHQgZGlyZWN0aW9uCnNraW5wYXJhbSBtb25vY2hyb21lIHRydWUKc2tpbnBhcmFtIHNoYWRvd2luZyBmYWxzZQpza2lucGFyYW0gY29tcG9uZW50U3R5bGUgcmVjdGFuZ2xlCmFjdG9yICJLbGllbiBBbmRyb2lkIiBhcyBBbmRyb2lkCmFjdG9yICJLbGllbiBXZWIiIGFzIFdlYkNsaWVudApjbG91ZCAiQ2xvdWRmbGFyZSBUdW5uZWxcbmhhYmlzaW4ubXkuaWQiIGFzIFR1bm5lbApjb21wb25lbnQgIk5naW54XG53ZWI6ODAiIGFzIE5naW54CmNvbXBvbmVudCAiRmFzdEFQSVxuYXBpOjgwMDAiIGFzIEFQSQpkYXRhYmFzZSAiTXlTUUwgOC4wXG5kYjozMzA2IiBhcyBEQgpBbmRyb2lkIC0tPiBUdW5uZWwgOiBIVFRQUyAvIEpTT04KV2ViQ2xpZW50IC0tPiBUdW5uZWwgOiBIVFRQUyAvIEpTT04KVHVubmVsIC0tPiBOZ2lueCA6IHByb3h5Ck5naW54IC0tPiBBUEkgOiAvYXV0aCAvcHJvZHVrXG4va2VyYW5qYW5nIC9wZXNhbmFuXG4vYWkgL2hlYWx0aApBUEkgLS0+IERCIDogU1FMQWxjaGVteSAvIFB5TXlTUUwKbm90ZSByaWdodCBvZiBBUEkKSldUIGF1dGhlbnRpY2F0aW9uClJvbGU6IHBlbWJlbGkgLyBwZW5qdWFsClFSIHBheW1lbnQgc2ltdWxhdGlvbgplbmQgbm90ZQpAZW5kdW1sCg==")
data=zlib.compress(s,9)[2:-4]
tab="0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-_"
def enc(b):
 out=""
 for i in range(0,len(b),3):
  x=b[i:i+3]+b"\0\0\0"; a,b1,c=x[0],x[1],x[2]
  out+=tab[a>>2]+tab[((a&3)<<4)|(b1>>4)]+tab[((b1&15)<<2)|(c>>6)]+tab[c&63]
 return out
url="https://www.plantuml.com/plantuml/png/"+enc(data)
open("docs-architecture.png","wb").write(urllib.request.urlopen(url,timeout=60).read())
