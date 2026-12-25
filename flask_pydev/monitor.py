import time
import json
import traceback
import logging
from concurrent.futures import ThreadPoolExecutor
import requests
from data_classes import Voltage_Data,AC_Data,\
    Temperature_Split_Data,Outside_Data
from data_classes_powland import PowLand_Data

from config_class import Config_Handler

class Monitor():
    def __init__(self,user_name,logger_name):
        self.logger_name=logger_name
        self.user_name=user_name
        self.config_handler=Config_Handler("json/monitor_config.json",self.logger_name)
        self.config=self.config_handler.loadUsingFile()
        print("config "+str(self.config))
        logging.getLogger(self.logger_name).info("Monitor config "+json.dumps(self.config.toJSON()))
        self.url=self.config.url
        self.url_powmr=self.config.url_powmr
        self.period=int(self.config.period)
        if self.period <= 0:
            raise ValueError("Monitor period must be greater than zero")

    def _poll(self, name, poll, *args, **kwargs):
        try:
            logging.getLogger(self.logger_name).info("Polling "+name)
            poll(*args, **kwargs)
        except Exception:
            logging.getLogger(self.logger_name).error(str(traceback.format_exc()))
  
    def run(self):
        td=Temperature_Split_Data("db/measure.db",self.logger_name)
        vd=Voltage_Data("db/measure.db",self.logger_name)
        acd=AC_Data("db/measure.db",self.logger_name)
        od=Outside_Data("db/measure.db",self.logger_name)
        pmd=PowLand_Data("db/measure_powmr.db",self.logger_name)
        next_run=time.monotonic()
        while True:
            next_run += self.period

            with requests.Session() as home_session:
                self._poll(
                    "homestation temperature",
                    td.poll_value,
                    self.url,
                    timeout=5,
                    session=home_session,
                    max_attempts=10,
                    retry_delay=0.25
                )
                self._poll("homestation voltage", vd.poll_value, self.url, session=home_session)
                self._poll("homestation AC", acd.poll_value, self.url, session=home_session)

            # Weather and PowLand use separate databases and sessions, so they
            # can run concurrently without competing for SQLite writes.
            with requests.Session() as weather_session, \
                    requests.Session() as powland_session:
                with ThreadPoolExecutor(max_workers=2) as executor:
                    weather_future=executor.submit(
                        self._poll,
                        "homestation weather",
                        od.poll_value,
                        session=weather_session
                    )
                    powland_future=executor.submit(
                        self._poll,
                        "powmr",
                        pmd.poll_value,
                        self.url_powmr,
                        mock=False,
                        session=powland_session
                    )
                    weather_future.result()
                    powland_future.result()

            delay=next_run-time.monotonic()
            if delay > 0:
                time.sleep(delay)
            else:
                next_run=time.monotonic()

def start():
    import logging.handlers
    handler = logging.handlers.RotatingFileHandler(
        'logs/error_monitor.log',
        maxBytes=1024 * 1024)
    handler.setFormatter(logging.Formatter('[%(asctime)s] %(levelname)s in %(module)s: %(message)s'))
    logger = logging.getLogger('monitor_logger')
    logger.setLevel(logging.INFO)
    logger.addHandler(handler)
    
    ch = Config_Handler("json/monitor_config.json",'monitor_logger')
    config = ch.loadUsingFile()
    try:
        logging.getLogger('monitor_logger').info("start")
        time.sleep(60)
        mon=Monitor(config.user_name,"monitor_logger")
        mon.run()
    except:
        logging.getLogger('monitor_logger').error(str(traceback.format_exc()))
     
if __name__ == "__main__":
    #import logging
    print("Monitor start")
    import logging.handlers
    handler = logging.handlers.RotatingFileHandler(
        'logs/error_monitor.log',
        backupCount=20,
        maxBytes=1024 * 1024)
    handler.setFormatter(logging.Formatter('[%(asctime)s] %(levelname)s in %(module)s: %(message)s'))
    logger = logging.getLogger('monitor_logger')
    logger.setLevel(logging.INFO)
    logger.addHandler(handler)
    
    ch = Config_Handler("json/monitor_config.json",'monitor_logger')
    config = ch.loadUsingFile()
    print(config.toJSON())
    #mail_config=read_mail_config()
    #logging.getLogger('monitor_logger').info(str(mail_config))
    try:
        logging.getLogger('monitor_logger').info("start")
        mon=Monitor(config.user_name,"monitor_logger")
        mon.run()
    except:
        logging.getLogger('monitor_logger').error(str(traceback.format_exc()))
