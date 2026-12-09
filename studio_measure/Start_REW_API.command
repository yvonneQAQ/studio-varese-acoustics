#!/bin/zsh
set -eu
if /usr/bin/curl --noproxy '*' --fail --silent --connect-timeout 1 --max-time 2 http://127.0.0.1:4735/application/commands >/dev/null 2>&1; then
  print -- 'REW API is already running on localhost:4735.'
  exit 0
fi
studio_rew_app="${REW_APP:-/Applications/REW.app}"
if [[ ! -d "$studio_rew_app" && -d /Applications/REW/REW.app ]]; then
  studio_rew_app=/Applications/REW/REW.app
fi
if [[ ! -d "$studio_rew_app" ]]; then
  print -u2 -- 'Install an API-capable REW separately; set REW_APP to its .app path.'
  exit 1
fi
/usr/bin/open -n -a "$studio_rew_app" --args -api
