import http.server,json,pathlib,re,socketserver,struct,subprocess,threading,urllib.request,time,http.client,socket
src=pathlib.Path('upstream/pkg/subcontrollers/feproxy/feproxy_configmap.go').read_text()
assert 'proxyPass := fmt.Sprintf("http://%s.%s.%s:%d", feSearchServiceName,' in src
assert 'feExternalServiceName' not in src
s=src.split('fmt.Sprintf(`',1)[1].split('`, resolver, proxyPass, feSearchServiceName)',1)[0]
conf=s.replace('%[1]s','127.0.0.1:15353').replace('%[2]s','http://mock-fe-search:18030').replace('%[3]s','mock-fe-search')
assert conf.count('proxy_set_header Content-Length "";')==3
assert conf.count('proxy_pass_request_body off;')==3
assert conf.count('proxy_http_version 1.1;')==1
pathlib.Path('probe').mkdir(exist_ok=True);pathlib.Path('probe/nginx.conf').write_text(conf)
events=[];dns_events=[]
class DNS(socketserver.BaseRequestHandler):
 def handle(self):
  b,so=self.request;i=12;labels=[]
  while b[i]:n=b[i];labels.append(b[i+1:i+1+n].decode());i+=n+1
  i+=1;qtype=struct.unpack('!H',b[i:i+2])[0];question=b[12:i+4];name='.'.join(labels);dns_events.append({'name':name,'type':qtype})
  answer=b''
  if qtype==1 and name=='mock-fe-search':answer=b'\xc0\x0c'+struct.pack('!HHIH',1,1,30,4)+socket.inet_aton('127.0.0.1')
  so.sendto(b[:2]+struct.pack('!HHHHH',0x8180,1,int(bool(answer)),0,0)+question+answer,self.client_address)
class Server(socketserver.ThreadingMixIn,http.server.HTTPServer):allow_reuse_address=True;daemon_threads=True
class Handler(http.server.BaseHTTPRequestHandler):
 protocol_version='HTTP/1.1'
 def handle_expect_100(self):return True # FE itself does not send 100; input is buffered by NGINX.
 def action(self):
  n=int(self.headers.get('Content-Length','0'));body=self.rfile.read(n) if n else b''
  events.append({'port':self.server.server_port,'length':self.headers.get('Content-Length'),'bytes':len(body),'body':body.decode(),'method':self.command,'path':self.path})
  port=self.server.server_port
  if port==18030 or port==18031:
   self.send_response(307);self.send_header('Location','http://mock-fe-search:18031'+self.path if port==18030 else 'http://127.0.0.1:18040'+self.path);self.send_header('Content-Length','0');self.end_headers()
  else:
   out=json.dumps({'Status':'OK','bytes':len(body)}).encode();self.send_response(200);self.send_header('Content-Length',str(len(out)));self.end_headers();self.wfile.write(out)
 do_PUT=action;do_POST=action;do_GET=action
 def log_message(self,*a):pass
servers=[]
for port in (18030,18031,18040):
 a=Server(('127.0.0.1',port),Handler);threading.Thread(target=a.serve_forever,daemon=True).start();servers.append(a)
dns=socketserver.UDPServer(('127.0.0.1',15353),DNS);threading.Thread(target=dns.serve_forever,daemon=True).start()
subprocess.run(['docker','run','--rm','--network','host','-v',str(pathlib.Path('probe/nginx.conf').resolve())+':/etc/nginx/nginx.conf:ro','nginx:1.28-alpine','nginx','-t'],check=True)
p=subprocess.Popen(['docker','run','--rm','--name','feproxy-template-ci','--network','host','-v',str(pathlib.Path('probe/nginx.conf').resolve())+':/etc/nginx/nginx.conf:ro','nginx:1.28-alpine'])
try:
 while True:
  try:urllib.request.urlopen('http://127.0.0.1:8080/nginx/health',timeout=1);break
  except Exception:
   if p.poll() is not None:raise RuntimeError('nginx exited')
   time.sleep(.1)
 cases=[]
 rows=[{'id':i,'text':'x'*400} for i in range(11)];body=json.dumps(rows,separators=(',',':')).encode();body+=b' '*(4703-len(body));assert len(body)==4703
 for op,method,data in [('begin','POST',b''),('load','PUT',body),('prepare','POST',b''),('commit','POST',b''),('begin','POST',b''),('rollback','POST',b''),('_stream_load','PUT',body)]:
  path='/api/test/table/_stream_load' if op=='_stream_load' else '/api/transaction/'+op
  start=len(events);c=http.client.HTTPConnection('127.0.0.1',8080,timeout=10);c.request(method,path,body=data,headers={'Expect':'100-continue','Content-Type':'application/json'});res=c.getresponse();out=json.loads(res.read());c.close();hops=events[start:]
  assert res.status==200 and out['Status']=='OK'
  assert [h['port'] for h in hops]==[18030,18031,18040],hops
  assert all(h['method']==method and h['path']==path for h in hops),hops
  if method=='PUT':assert hops[0]['length'] is None and hops[1]['length'] is None and hops[0]['bytes']==hops[1]['bytes']==0
  assert hops[2]['body']==data.decode()
  cases.append({'operation':op,'method':method,'finalBytes':len(data),'hops':[{k:v for k,v in h.items() if k!='body'} for h in hops]})
 assert any(x['name']=='mock-fe-search' and x['type']==1 for x in dns_events)
 result={'result':'PASS','headlessFirstHop':True,'dnsRequests':dns_events,'cases':cases,'noBusinessClusterUsed':True};pathlib.Path('probe/result.json').write_text(json.dumps(result,indent=2));print(json.dumps(result))
finally:
 subprocess.run(['docker','stop','feproxy-template-ci'],check=False)
 dns.shutdown()
 for s in servers:s.shutdown()
