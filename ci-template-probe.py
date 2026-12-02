import http.server,json,pathlib,re,socketserver,subprocess,threading,urllib.request
src=pathlib.Path('upstream/pkg/subcontrollers/feproxy/feproxy_configmap.go').read_text();template=src.split('fmt.Sprintf(`',1)[1].split('`, resolver, proxyPass, feSearchServiceName)',1)[0]
conf=template.replace('%[1]s','127.0.0.1').replace('%[2]s','http://127.0.0.1:18030').replace('%[3]s','mock-fe-search')
assert conf.count('proxy_set_header Content-Length "";')==3
assert conf.count('proxy_pass_request_body off;')==3
assert conf.count('proxy_pass_request_body on;')==1
pathlib.Path('probe').mkdir(exist_ok=True);pathlib.Path('probe/nginx.conf').write_text(conf)
events=[]
class Server(socketserver.ThreadingMixIn,http.server.HTTPServer):allow_reuse_address=True
class Handler(http.server.BaseHTTPRequestHandler):
 def do_PUT(self):
  n=int(self.headers.get('Content-Length','0'));body=self.rfile.read(n) if n else b'';events.append({'port':self.server.server_port,'length':self.headers.get('Content-Length'),'body':body.decode()})
  if self.server.server_port==18030:
   self.send_response(307);self.send_header('Location','http://127.0.0.1:18031/mock-fe-search');self.send_header('Content-Length','0');self.end_headers()
  elif self.server.server_port==18031:
   self.send_response(307);self.send_header('Location','http://127.0.0.1:18040/api/transaction/load');self.send_header('Content-Length','0');self.end_headers()
  else:
   data=json.dumps({'Status':'OK','body':body.decode()}).encode();self.send_response(200);self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
 def log_message(self,*a):pass
servers=[]
for port in (18030,18031,18040):
 s=Server(('127.0.0.1',port),Handler);threading.Thread(target=s.serve_forever,daemon=True).start();servers.append(s)
subprocess.run(['docker','run','--rm','--network','host','-v',str(pathlib.Path('probe/nginx.conf').resolve())+':/etc/nginx/nginx.conf:ro','nginx:1.28-alpine','nginx','-t'],check=True)
p=subprocess.Popen(['docker','run','--rm','--name','feproxy-template-ci','--network','host','-v',str(pathlib.Path('probe/nginx.conf').resolve())+':/etc/nginx/nginx.conf:ro','nginx:1.28-alpine'])
try:
 import time
 while True:
  try:
   urllib.request.urlopen('http://127.0.0.1:8080/nginx/health',timeout=1);break
  except Exception:
   if p.poll() is not None:raise RuntimeError('nginx exited')
   time.sleep(.1)
 body=b'{"session":"ci-only"}'
 response=json.load(urllib.request.urlopen(urllib.request.Request('http://127.0.0.1:8080/api/transaction/load',method='PUT',data=body,headers={'Expect':'100-continue','Content-Type':'application/json'}),timeout=10))
 assert [e['port'] for e in events]==[18030,18031,18040],events
 assert events[0]['length'] is None and events[1]['length'] is None,events
 assert events[2]['body']==body.decode(),events
 assert response['Status']=='OK'
 print(json.dumps({'result':'PASS','hops':events,'response':response}))
 pathlib.Path('probe/result.json').write_text(json.dumps({'result':'PASS','hops':events,'response':response},indent=2))
finally:
 subprocess.run(['docker','stop','feproxy-template-ci'],check=False)
 for s in servers:s.shutdown()
