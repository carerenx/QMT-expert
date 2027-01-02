from pathlib import Path
import urllib.request,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_historical_constituent_action_audit_20270102';P=O/'issuer_pdfs';P.mkdir(exist_ok=True)
urls={'600150_2022-08-16':'https://static.sse.com.cn/disclosure/listedinfo/announcement/c/new/2022-08-10/600150_20220810_1_fbN4dTlF.pdf','600827_2020-08-06':'https://static.sse.com.cn/disclosure/listedinfo/announcement/c/2020-07-31/600827_20200731_1.pdf','601865_2020-11-09':'https://static.sse.com.cn/disclosure/listedinfo/announcement/c/2020-11-03/601865_20201103_2.pdf'}
out=[]
for k,url in urls.items():
 try:
  q=urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0','Referer':'https://www.sse.com.cn/'}),timeout=20);v=q.read();valid=v.startswith(b'%PDF');p=P/(k+'.pdf')
  if valid:p.write_bytes(v)
  out.append(dict(key=k,url=url,status=q.status,bytes=len(v),valid=valid,sha=hashlib.sha256(v).hexdigest() if valid else ''))
 except Exception as e:out.append(dict(key=k,url=url,error=str(e)))
print(out,flush=True);(O/'official_pdf_download.json').write_text(json.dumps(out,indent=2))


