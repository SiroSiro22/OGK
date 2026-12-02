"""Authenticated encryption for sensitive SQLite text fields."""
from functools import lru_cache
from pathlib import Path
from sqlalchemy.types import TypeDecorator,Text


@lru_cache(maxsize=1)
def cipher():
    from Agent.ogk_agent.cache_crypto import CacheCipher,cache_key
    directory=Path(__file__).resolve().parents[2]/'.local'
    directory.mkdir(parents=True,exist_ok=True)
    return CacheCipher(cache_key(directory/'server-data'))


class EncryptedText(TypeDecorator):
    impl=Text
    cache_ok=True
    def __init__(self,context):self.context=context;super().__init__()
    def process_bind_param(self,value,dialect):return None if value is None else cipher().encode(str(value),self.context)
    def process_result_value(self,value,dialect):return None if value is None else cipher().decode(value,self.context)


FIELDS={'children':['name'],'devices':['name'],'policies':['blocked_apps_json','blocked_domains_json','safe_domains_json','weekly_slots_json','application_rules_json','dns_options_json'],'usage_events':['subject'],'child_requests':['subject','reason','parent_response'],'audit_logs':['actor','old_value_json','new_value_json'],'device_commands':['reason']}
FIELDS['policies'].append('application_budgets_json')


def migrate_sensitive_text(engine):
    from sqlalchemy import text
    with engine.begin() as connection:
        legacy=connection.execute(text("SELECT value FROM app_settings WHERE key='encryption_v1'")).first() is None
        commands_legacy=connection.execute(text("SELECT value FROM app_settings WHERE key='encryption_v2'")).first() is None
        ip_legacy=connection.execute(text("SELECT value FROM app_settings WHERE key='encryption_v3'")).first() is None
        resolution_legacy=connection.execute(text("SELECT value FROM app_settings WHERE key='encryption_v4'")).first() is None
        budgets_legacy=connection.execute(text("SELECT value FROM app_settings WHERE key='encryption_app_budgets_v1'")).first() is None
        fields={table:list(columns) for table,columns in FIELDS.items()}
        fields['audit_logs'].append('source_ip')
        fields['child_requests'].append('resolution_json')
        for table,columns in fields.items():
            rows=connection.execute(text('SELECT id,'+','.join(columns)+' FROM '+table)).mappings().all()
            for row in rows:
                for column in columns:
                    value=row[column]
                    if value is None:continue
                    context=table+'.'+column
                    upgrade=legacy or (table=='device_commands' and commands_legacy) or (table=='audit_logs' and column=='source_ip' and ip_legacy) or (table=='child_requests' and column=='resolution_json' and resolution_legacy)
                    upgrade=upgrade or (table=='policies' and column=='application_budgets_json' and budgets_legacy)
                    plaintext=cipher().decode(value,context,legacy=upgrade)
                    if upgrade:connection.execute(text(f'UPDATE {table} SET {column}=:value WHERE id=:id'),{'value':cipher().encode(plaintext,context),'id':row['id']})
        if legacy:connection.execute(text("INSERT INTO app_settings(key,value) VALUES ('encryption_v1','1')"))
        if commands_legacy:connection.execute(text("INSERT INTO app_settings(key,value) VALUES ('encryption_v2','1')"))
        if ip_legacy:connection.execute(text("INSERT INTO app_settings(key,value) VALUES ('encryption_v3','1')"))
        if resolution_legacy:connection.execute(text("INSERT INTO app_settings(key,value) VALUES ('encryption_v4','1')"))
        if budgets_legacy:connection.execute(text("INSERT INTO app_settings(key,value) VALUES ('encryption_app_budgets_v1','1')"))
    if legacy or commands_legacy or ip_legacy or resolution_legacy:
        with engine.connect() as connection:
            connection.exec_driver_sql('PRAGMA secure_delete=ON')
            connection.exec_driver_sql('VACUUM')
