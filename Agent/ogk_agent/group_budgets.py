"""Independent foreground group clocks; classify only unambiguous SHA-256 snapshots."""
import threading
from datetime import date,timedelta
from .app_policy import resolve_rule

GROUPS={'education','entertainment','social','games','age_inappropriate','unclassified'}


class GroupBudgets:
    def __init__(self,store):
        self.store=store;self.mutex=threading.RLock();self.days=store.get_state('app_group_time',{});self.deleted=False

    def sample(self,day,seconds,subject,snapshots,policy):
        with self.mutex:
            if self.deleted:return set()
            limits=policy.get('application_budgets',{})
            if not limits:return set()
            usage=self.days.setdefault(day,{})
            signed=policy.get('group_usage',{}) if policy.get('group_usage_day')==day else {}
            for key,value in signed.get('own',{}).items():usage[key]=max(usage.get(key,0),value)
            matches={snapshot.sha256 for snapshot in snapshots if snapshot.name.casefold()==(subject or '').casefold()}
            rule=resolve_rule(policy.get('application_rules',[]),next(iter(matches))) if len(matches)==1 else None
            group=rule.get('group','unclassified') if rule else 'unclassified'
            if group not in GROUPS:group='unclassified'
            if seconds>0:usage[group]=min(86400,usage.get(group,0)+seconds)
            cutoff=(date.fromisoformat(day)-timedelta(days=89)).isoformat()
            self.days={key:value for key,value in self.days.items() if key>=cutoff}
            self.store.set_state('app_group_time',self.days)
            exhausted=set()
            for group,minutes in limits.items():
                total=signed.get('totals',{}).get(group,0)+max(0,usage.get(group,0)-signed.get('own',{}).get(group,0))
                if minutes is not None and total>=minutes*60:exhausted.add(group)
            return exhausted

    def snapshots(self,current_day=None):
        with self.mutex:
            if self.deleted:return []
            if current_day:
                cutoff=(date.fromisoformat(current_day)-timedelta(days=89)).isoformat()
                self.days={key:value for key,value in self.days.items() if key>=cutoff}
                self.store.set_state('app_group_time',self.days)
            return [(day,{key:int(value) for key,value in groups.items()}) for day,groups in self.days.items()]

    def clear(self):
        with self.mutex:self.days={};self.deleted=True
