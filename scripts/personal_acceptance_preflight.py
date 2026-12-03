"""Read-only dependency inventory and owner-attested process measurements.

Never installs, starts applications, reads credentials or controls hardware.
Writes only a NEW evidence file. Labels don't prove that an activity occurred.
"""
import argparse
from datetime import datetime,timezone
import importlib.util
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time

# The project root, so the time zone report is the project's own and not a
# second copy of it.
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def preflight():
    tools={}
    for name in ('ffmpeg','ffprobe','tesseract'):
        executable=shutil.which(name)
        if name == 'tesseract' and not executable:
            # Match the application's approved Windows install-folder fallback.
            from core.ocr import tesseract_executable, OcrUnavailable
            try:
                executable=tesseract_executable()
            except OcrUnavailable:
                executable=None
        fact={'available':False,'path':executable or ''}
        if executable:
            try:
                result=subprocess.run([executable,'--version' if name=='tesseract' else '-version'],
                                      capture_output=True,text=True,timeout=5)
                fact.update(available=result.returncode==0,exit_code=result.returncode,
                            version=(result.stdout or result.stderr).splitlines()[:1])
            except (OSError,subprocess.TimeoutExpired) as error:fact['error']=type(error).__name__
        tools[name]=fact
    try:
        from core.timezones import status as timezone_status
        zones=timezone_status()
    except Exception as error:
        zones={'error':f'{type(error).__name__}: {error}'}
    return {'at':datetime.now(timezone.utc).isoformat(),'platform':platform.platform(),
            'python':platform.python_version(),'dependencies':{name:importlib.util.find_spec(name) is not None
               for name in ('pytest','PySide6','httpx','psutil','pypdf','playwright','keyring','tzdata')},
            'tools':tools,'timezones':zones,'windows_live_acceptance':'NOT RUN','google_live_acceptance':'NOT RUN',
            'installation_performed':False}


def measure(pid,activity,seconds):
    import psutil
    process=psutil.Process(pid);created=process.create_time();members={};samples=[]
    deadline=time.monotonic()+max(1,seconds)
    while time.monotonic()<deadline:
        if not process.is_running() or process.create_time()!=created:
            return {'status':'FAIL','reason':'Observed process exited or PID identity changed.','samples':samples}
        current=[process]+process.children(recursive=True)
        cpu=0.;ram=0
        for member in current:
            try:
                identity=(member.pid,member.create_time())
                if identity not in members:
                    members[identity]=member;member.cpu_percent(None)
                else:cpu+=members[identity].cpu_percent(None)
                ram+=member.memory_info().rss
            except (psutil.NoSuchProcess,psutil.AccessDenied):continue
        samples.append({'at':datetime.now(timezone.utc).isoformat(),'cpu_percent_one_core':cpu,'rss_bytes':ram})
        time.sleep(min(1,max(.05,deadline-time.monotonic())))
    return {'status':'SOURCE PASS','activity_label_owner_attested':activity,'activity_independently_verified':False,
            'pid':pid,'process_created':created,'seconds':seconds,'samples':samples,
            'note':'These are real process samples. The label alone is not live functional acceptance.'}


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--json',help='new output path; existing files are refused')
    parser.add_argument('--pid',type=int,help='existing JARVIS PID, never launches a process')
    parser.add_argument('--activity',choices=['idle','continuous_voice','background_listening','browser_task',
        'google_sync','coding_mission','capcut_export','one_hour'],default='idle')
    parser.add_argument('--seconds',type=int,default=30)
    args=parser.parse_args(argv)
    result=preflight()
    if args.pid:
        if importlib.util.find_spec('psutil') is None:parser.error('psutil is missing; owner approval is required before installing dependencies.')
        if not 1<=args.seconds<=3600:parser.error('Use 1 to 3600 seconds.')
        result['measurement']=measure(args.pid,args.activity,args.seconds)
    output=json.dumps(result,indent=2)
    if args.json:
        with open(args.json,'x',encoding='utf-8') as file:file.write(output+'\n')
    print(output)
    return 0

if __name__=='__main__':raise SystemExit(main())
