// Opt-in peer view. Only aggregate integers reach the network.
'use strict';
const http = require('node:http');
const fs = require('node:fs');
const os = require('node:os');
const net = require('node:net');
const { isMainThread } = require('node:worker_threads');
const ipNum = ip => ip.split('.').reduce((sum, octet) => sum * 256 + Number(octet), 0);
function scope(address, records) {
  if (!net.isIPv4(address) || !/^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)/.test(address))
    throw Error('请选择本机可信私网 IPv4');
  const nic = records.find(it => it.address === address && !it.internal && it.cidr);
  const prefix = Number(nic?.cidr.split('/')[1]);
  if (!nic || !Number.isInteger(prefix) || prefix < 1 || prefix > 30)
    throw Error('无法核实共享网卡或子网');
  const size = 2 ** (32 - Math.max(prefix, 24));
  const start = Math.floor(ipNum(address) / size) * size;
  return ip => net.isIPv4(ip) && ipNum(ip) > start && ipNum(ip) < start + size - 1;
}
function page(input) {
  const labels = {local:'当前研发', develop:'集成分支', main:'发布分支'};
  const states = ['DONE','REVIEW','IN_PROGRESS','READY','BLOCKED'];
  const rows = Object.entries(labels).map(([key,title]) => {
    const view = input.views[key];
    const cells = states.map(s => {
      const n = view?.[s];
      return '<td>' + (Number.isSafeInteger(n) && n >= 0 ? n : '—') + '</td>';
    });
    return '<tr><th>' + title + '</th>' + cells.join('') + '</tr>';
  });
  const time = /^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$/.test(input.time) ? input.time : '';
  return '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta http-equiv="refresh" content="15">' +
    '<meta name="viewport" content="width=device-width,initial-scale=1"><title>只读研发摘要</title>' +
    '<style>body{font:16px system-ui;color:#182d37;background:#f5f8fa;margin:6vw auto;max-width:850px;padding:1rem}table{width:100%;font-size:clamp(12px,2vw,16px);border-collapse:collapse}th,td{padding:1em .25em;text-align:center;border-bottom:1px solid #cddce2}thead{color:#075d60;background:#e0f2ef}</style>' +
    '<h1>研发摘要</h1><p>只读 · 北京时间 ' + time + '</p><table><thead><tr><th>来源</th><th>完成</th><th>评审</th><th>进行</th><th>就绪</th><th>受阻</th></tr></thead><tbody>' +
    rows.join('') + '</tbody></table><p>仅列五类台账状态。缺少快照时显示 —</p></html>';
}
function serve(ip, port, file) {
  const allowed = scope(ip, Object.values(os.networkInterfaces()).flat());
  if (!allowed(ip)) throw Error('请选择有效的主机地址');
  const app = http.createServer((req,res) => {
    const reject = n => {res.writeHead(n); res.end();};
    if (req.headers.host !== ip + ':' + port || !allowed(req.socket.remoteAddress)) return reject(403);
    if (!['GET','HEAD'].includes(req.method)) return reject(405);
    if (!['/','/index.html'].includes(req.url)) return reject(404);
    try {
      const body = page(JSON.parse(fs.readFileSync(file, 'utf8')));
      res.writeHead(200,{'Content-Type':'text/html; charset=utf-8','Cache-Control':'no-store',
        'Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'"});
      res.end(body);
    } catch {reject(503);}
  });
  app.listen(port, ip, () => console.log('只读摘要 http://' + ip + ':' + port + '/'));
}
if (require.main === module && isMainThread) {
  const [, , ip, port, file] = process.argv;
  const parent = process.ppid;
  serve(ip, Number(port), file);
  setInterval(() => {try {process.kill(parent, 0);} catch {process.exit(0);}}, 3000).unref();
}
module.exports = {scope, page};
