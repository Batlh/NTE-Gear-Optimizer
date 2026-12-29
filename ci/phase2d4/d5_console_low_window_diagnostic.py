"""Only the failed low-window correctness case, with cause evidence, in CI."""

from pathlib import Path
import faulthandler, json, os, sys, time

assert os.environ.get('GITHUB_ACTIONS') == 'true' and sys.platform == 'win32'
out = Path('build/d5_low_window_diagnostic')
out.mkdir(parents=True, exist_ok=False)
stream = (out / 'STACKS.txt').open('w', encoding='utf-8', newline='\n')
faulthandler.enable(file=stream)
faulthandler.dump_traceback_later(30, repeat=True, file=stream)
source = Path('ci/phase2d1c/fixed_windows.py')
sys.argv = [str(source), '412x500', '1.3']
text = source.read_text(encoding='utf-8')
patch = r"""
import time
original_advance=FixedConsoleProbe.advance
def observed_advance(self,dt):
    frame=getattr(self.actions,'gi_frame',None)
    console=getattr(getattr(self,'inventory_menu',None),'console',None)
    state={'time':time.monotonic(),'next_line':frame.f_lineno if frame else None,'window':list(Window.size)}
    if console and console.popup:
        state.update(selected=console.selected,placements=len(console.plan['placements']),board=[*console.board.pos,*console.board.size],list=[*console.selector.pos,*console.selector.size])
    with Path('build/d5_low_window_diagnostic/ADVANCE.jsonl').open('a',encoding='utf-8',newline='\n') as f:f.write(json.dumps(state)+'\n')
    return original_advance(self,dt)
observed_advance.__name__ = 'advance'
FixedConsoleProbe.advance=observed_advance
app = FixedConsoleProbe()
"""
assert text.count('app = FixedConsoleProbe()') == 1
text = text.replace('app = FixedConsoleProbe()', patch)
exec(
    compile(text, str(source), 'exec'),
    {'__file__': str(source), '__name__': '__main__'},
)
