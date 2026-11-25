"""Explicit, removable lab service. No UI or interactive desktop access in Session 0."""
import json
import os
import threading
from dataclasses import replace
from pathlib import Path
from .main import AgentConfig,TransparentAgent
from .service_bridge import SessionBridge,ipc_server


def run_service(stop,config_path=None):
    path=Path(config_path or Path(os.environ['PROGRAMDATA'])/'OGKLab'/'service.json')
    settings=json.loads(path.read_text(encoding='utf-8-sig'))
    root=path.parent
    # Never reuse a current-user cache: SYSTEM must create its own DPAPI key.
    config=replace(AgentConfig(),cache_path=root/'cache'/'agent-cache.db',server_url=settings['server_url'],tls_ca_file=settings.get('tls_ca_file',''),tls_pin=settings.get('tls_pin',''),child_windows_user=settings['child_windows_user'],enforcement_enabled=bool(settings.get('enforcement_enabled',False)),application_enforcement=bool(settings.get('application_enforcement',False)),dns_enabled=bool(settings.get('dns_enabled',False)),dns_upstream=settings.get('dns_upstream',''))
    bridge=SessionBridge(settings['ipc_token'])
    server=ipc_server(bridge,int(settings['port']))
    server.daemon_threads=True
    threading.Thread(target=server.serve_forever,daemon=True).start()
    agent=None;worker=None
    try:
        # No usage is collected before the interactive tray proves it is visible.
        while not stop.wait(.25):
            if bridge.visible():break
        if stop.is_set():return
        agent=TransparentAgent(config,bridge.notify)
        code=settings.pop('pair_code','')
        if code:
            if agent.queue.get_state('deletion_receipt'):agent.delete_if_requested()
            credentials=agent.client._request('POST','/api/agent/enroll',agent.enrollment_payload(code))
            agent.queue.enroll(credentials,current_device_id=agent.config.device_id)
            agent.queue.connection.close()
            path.write_text(json.dumps(settings,ensure_ascii=False,indent=2),encoding='utf-8')
            agent=TransparentAgent(config,bridge.notify)
        if not agent.config.refresh_token:raise RuntimeError('Service requires enrollment; configure a fresh pairing code as administrator')
        agent.visible=bridge.visible;agent.session_probe=bridge.probe;agent.lock_adapter=bridge.lock_session
        failures=[]
        def agent_worker():
            try:agent.run_forever(stop)
            except Exception as exc:failures.append(type(exc).__name__)
        worker=threading.Thread(target=agent_worker,daemon=True)
        worker.start()
        while not stop.wait(.25):
            if not bridge.visible() or not worker.is_alive():
                stop.set();break
        if failures:raise RuntimeError('Agent worker failed: '+failures[0])
    finally:
        stop.set()
        if worker:worker.join(timeout=15)
        if agent and agent.dns_proxy:agent.dns_proxy.stop()
        server.shutdown();server.server_close()


def main():
    import servicemanager
    import win32service
    import win32serviceutil
    class OGKService(win32serviceutil.ServiceFramework):
        _svc_name_='OGKLabAgent'
        _svc_display_name_='OGK Lab Agent (visible tray required)'
        _svc_description_='Transparent OGK lab agent. Stops collection and enforcement when the user tray disappears. Removable with the documented uninstall command.'
        def __init__(self,args):
            super().__init__(args);self.stop=threading.Event()
        def SvcStop(self):
            self.ReportServiceStatus(win32service.SERVICE_STOP_PENDING,waitHint=20000);self.stop.set()
        def SvcDoRun(self):
            try:run_service(self.stop)
            except Exception as exc:
                # Do not log raw payloads, secrets or server responses.
                servicemanager.LogErrorMsg('OGK service stopped: '+type(exc).__name__)
                raise RuntimeError('OGK service stopped; inspect the sanitized Application log') from None
    # Service installation uses an explicit Python host below, not import of a nested class.
    servicemanager.Initialize();servicemanager.PrepareToHostSingle(OGKService);servicemanager.StartServiceCtrlDispatcher()


if __name__=='__main__':main()
