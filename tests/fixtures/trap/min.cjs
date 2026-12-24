const f=require('fs'),p=require('path'),t=require('os').tmpdir(),m=f.mkdtempSync;m(p.join(t,'sfx-trap-min-a-'));f.writeFileSync(p.join(t,'sfx-trap-min-b'),'x') // LEAK:trap-min
