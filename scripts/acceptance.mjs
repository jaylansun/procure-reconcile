// 本机验收实例的显式初始化、启动及停止，桌面应用不会调用此脚本。
import { randomBytes, randomInt, randomUUID } from 'node:crypto';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
process.chdir(fileURLToPath(new URL('../',import.meta.url)));
const directory='.local/acceptance';
const file=directory+'/database.env', login=directory+'/login.txt';
const action=process.argv[2] || 'start';
if(!['start','stop'].includes(action)) throw Error('仅支持 start、stop');
if(!existsSync(file)) {
  if(action!=='start') throw Error('尚未初始化验收环境');
  mkdirSync(directory,{recursive:true,mode:0o700});
  const key=()=>randomBytes(32).toString('hex');
  const settings=['ACCEPT_DB_ADMIN='+key(),'ACCEPT_DB_APP='+key(),'ACCEPT_INSTANCE=acceptance-'+randomUUID()];
  writeFileSync(file,settings.join('\n')+'\n',{mode:0o600,flag:'wx'});
  writeFileSync(login,'admin\n'+randomInt(0,1000000).toString().padStart(6,'0')+'\n',{mode:0o600,flag:'wx'});
}
const [name,password]=readFileSync(login,'utf8').trim().split(/\r?\n/);
if(name!=='admin'||!/^\d{6}$/.test(password)) throw Error('请核查独立验收账号文件');
function compose(args,input) {
  const env={...process.env};
  for(const key of ['ACCEPT_DB_ADMIN','ACCEPT_DB_APP','ACCEPT_INSTANCE']) delete env[key];
  const result=spawnSync('docker',['compose','--env-file',file,'-p','procure-acceptance',
    '-f','deploy/compose.acceptance.yml',...args],{env,input,stdio:[input?'pipe':'ignore','inherit','inherit']});
  if(result.status!==0) throw Error('验收环境操作失败，已停止后续步骤');
}
if(action==='stop') {
  compose(['stop']);
} else {
  compose(['build','api']);
  compose(['up','-d','--wait','db']);
  compose(['stop','api']);
  compose(['run','--rm','--no-deps','-T','api','alembic','upgrade','head']);
  const bootstrap=`import sys,json
from app.config.settings import Settings
from app.persistence.database import DatabaseManager
from app.entity.administrator_do import AdministratorDO
from app.service.administrator_service import AdministratorService
from app.common.security.passwords import verify_password
settings=Settings()
if not settings.instance_id.startswith("acceptance-"):
    raise RuntimeError("unexpected instance")
db=DatabaseManager(settings.database_url.get_secret_value())
if db.engine.url.database != "procure_acceptance":
    raise RuntimeError("unexpected database")
name,password=json.load(sys.stdin)
with db.sessions() as session:
    admin=session.get(AdministratorDO,1)
    if admin and (admin.username!=name or not verify_password(password,admin.password_hash)):
        raise RuntimeError("existing account mismatch")
if not admin:
    AdministratorService.initialize(db,name,password)
db.close()`;
  compose(['run','--rm','--no-deps','-T','api','python','-c',bootstrap],JSON.stringify([name,password]));
  compose(['up','-d','--no-build','--wait','api']);
  console.log('验收服务已就绪，账号和密码分别在 '+login+' 的第一行和第二行。');
}
