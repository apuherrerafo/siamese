#!/usr/bin/env node
'use strict';
const path = require('node:path');
const {spawnSync} = require('node:child_process');
const scripts = {
  install:'install.py', demo:'quickstart.py', flow:'examples/flow.py',
  check:'plugins/siamese/skills/siamese/scripts/verify_target.py'
};
const mode = process.argv[2] || 'install';
if (!Object.hasOwn(scripts,mode)) {
  console.log('siamese demo | flow | check <arguments> | install codex | install claude');
  process.exit(mode && !['--help','-h'].includes(mode) ? 2 : 0);
}
const py = process.platform === 'win32' ? ['py','-3'] : ['python3'];
const result = spawnSync(py[0],[...py.slice(1),'-B',path.resolve(__dirname,'..',scripts[mode]),
  ...process.argv.slice(3)],{stdio:'inherit',shell:false});
if (result.error) console.error(result.error.message);
process.exit(result.status ?? 1);
