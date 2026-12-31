"""Observe an unchanged legacy driver before it tears down its browser on error."""

import hashlib
import json
import os
from pathlib import Path
import runpy
import time
import traceback

assert os.environ.get('GITHUB_ACTIONS') == 'true'
from playwright.sync_api import Locator

out = Path('build/d5c_legacy_open_observer')
out.mkdir(parents=True, exist_ok=False)
source = Path('ci/phase2d5b/web.py')
source_hash = hashlib.sha256(source.read_bytes()).hexdigest()
observations = []
original = Locator.select_option


def observe(locator, stage):
    row = {'stage': stage, 'time': time.perf_counter()}
    try:
        page = locator.page
        row['dom'] = page.evaluate("""()=>{
          const visible=e=>!!e&&e.getClientRects().length>0;
          const list=document.getElementById('console-list');
          return {dialogOpen:document.getElementById('library-dialog')?.open,
            title:document.getElementById('library-title')?.textContent,
            listExists:!!list,listVisible:visible(list),
            planSelects:[...document.querySelectorAll('select[aria-label="Plan"]')].map(e=>({visible:visible(e),value:e.value,options:e.options.length})),
            focus:{tag:document.activeElement?.tagName,id:document.activeElement?.id},
            bodyText:document.getElementById('library-body')?.innerText.slice(0,600)};
        }""")
        if stage == 'failed':
            page.screenshot(path=str(out / ('failure_' + str(len(observations)) + '.png')), full_page=True)
            row['worker'] = page.evaluate("""async()=>{
              const s=(await window.__nte_rpc({op:'store_console_state'})).payload;
              return {hasPlan:!!s.plan,planId:s.plan?.id,rows:s.rows?.length,selected:s.selected,plans:s.plans?.length};
            }""")
    except Exception:
        row['observation_error'] = traceback.format_exc()
    observations.append(row)
    (out / 'OBSERVATIONS.json').write_text(json.dumps(observations, ensure_ascii=False, indent=2) + '\n', encoding='utf-8', newline='\n')


def selected(locator, *args, **kwargs):
    is_plan = 'Plan' in str(locator)
    if is_plan:
        observe(locator, 'before')
    try:
        result = original(locator, *args, **kwargs)
    except Exception:
        if is_plan:
            observe(locator, 'failed')
        raise
    if is_plan:
        observe(locator, 'after')
    return result


Locator.select_option = selected
try:
    runpy.run_path(str(source), run_name='__main__')
finally:
    Locator.select_option = original
    assert hashlib.sha256(source.read_bytes()).hexdigest() == source_hash
    (out / 'PROVENANCE.json').write_text(json.dumps({'unchanged_legacy_driver': str(source), 'sha256': source_hash, 'observation_only': True, 'assertions_and_timeouts_unchanged': True}, indent=2) + '\n', encoding='utf-8', newline='\n')
