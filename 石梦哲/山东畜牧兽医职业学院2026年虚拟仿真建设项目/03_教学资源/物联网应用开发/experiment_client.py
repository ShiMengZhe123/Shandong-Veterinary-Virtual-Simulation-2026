
"""Run a reproducible lab against the local SmartEdu XR simulator."""
import argparse
import getpass
import json
from http.cookiejar import CookieJar
from urllib.request import build_opener, HTTPCookieProcessor, ProxyHandler, Request

ENVIRONMENT_CHANNELS = ("temperature_C", "humidity_pct", "smoke_demo_ppm", "co2_ppm")
AGRICULTURE_ACTUATORS = ("shade", "ventilation", "skylight", "cooling_pad", "irrigation")

CASES = {
    "campus": ("e02-01",[("issue",None),("credit",12),("debit",5),("retire",None)]),
    "125k-serial": ("e01-05", [("open", None), ("inventory", None), ("close", None)]),
    "15693-serial": ("e03-07", [("open", None), ("inventory", None), ("close", None)]),
    "15693-afi-lock": ("e03-19", [("afi", 34), ("inventory", None), ("lock_afi", None), ("afi", 35)]),
    "15693-dsfid-lock": ("e03-20", [("dsfid", 4), ("layout", None), ("lock_dsfid", None), ("dsfid", 5)]),
    "15693-security-range": ("e03-22", [("lock", None), ("security", None), ("security_range", 3)]),
    "24g-serial": ("e05-04", [("open", None), ("inventory", None), ("close", None)]),
    "24g-data": ("e05-02", [("write", "ACTIVE"), ("read", None)]),
    "125k-label": ("e01-03", [("inventory", None), ("read", None)]),
    "14443-serial": ("e02-08", [("open", None), ("inventory", None), ("close", None)]),
    "14443-label": ("e02-09", [("open", None), ("inventory", None)]),
    "14443-auth": ("e02-10", [("authorize", "wrong"), ("authorize", "demo")]),
    "14443-block": ("e02-11", [("authorize", "demo"), ("write", "LAB"), ("read", None)]),
    "14443-wallet": ("e02-12", [("issue", None), ("credit", 12), ("debit", 5)]),
    "14443-sleep": ("e02-16", [("sleep", None), ("inventory", None), ("wake", None), ("inventory", None)]),
    "blocks": ("e03-03",[("inventory",None),("write","BOOK"),("read",None)]),
    "15693-antenna": ("e03-05", [("channel", 1), ("inventory", None)]),
    "15693-all-tags": ("e03-11", [
        ("open", None), ("inventory_mode", "afi"), ("filter", 0), ("inventory", None),
        ("inventory_mode", "all"), ("inventory", None), ("close", None),
    ]),
    "15693-locked-block": ("e03-04", [("write", "BOOK"), ("lock", None), ("write", "NEXT")]),
    "15693-afi": ("e03-19", [("afi", 34), ("inventory", None)]),
    "15693-dsfid": ("e03-20", [("dsfid", 4), ("layout", None)]),
    "15693-system-info": ("e03-21", [("layout", None)]),
    "24g-label": ("e05-05", [("inventory", None)]),
    "gateway": ("e06-09",[("connect",None),("ping",None)]),
    "discover": ("e06-10", [("connect", None), ("discover", None)]),
    "read-sensor": ("e06-11", [("connect", None), ("read_sensor", "humidity_pct")]),
    "set-sensor": ("e06-12", [
        ("connect", None), ("set_sensor", "humidity_pct=62"), ("verify_sensor", "humidity_pct"),
    ]),
    "agriculture": ("e06-18",[("connect",None),("sample",None),("irrigate",None),("sample",None)]),
    "agriculture-controls": ("e06-18", [
        ("connect", None), ("sample", None), ("read_actuators", None),
        *[("set_actuator", actuator + "=on") for actuator in AGRICULTURE_ACTUATORS[:-1]],
        ("irrigate", None), ("read_actuators", None), ("sample", None),
        *[("set_actuator", actuator + "=off") for actuator in AGRICULTURE_ACTUATORS],
        ("read_actuators", None),
    ]),
    "environment": ("e06-02", [("connect", None), ("sample", None)]),
    "environment-monitor": ("e06-11", [
        ("connect", None),
        *[("read_sensor", channel) for channel in ENVIRONMENT_CHANNELS],
    ]),
    "smoke": ("e06-03", [("connect", None), ("sample", None)]),
    "vibration": ("e06-04", [("connect", None), ("sample", None)]),
    "infrared": ("e06-05", [("connect", None), ("sample", None)]),
    "display": ("e06-06", [("connect", None), ("display", "26.4")]),
    "relay": ("e06-07", [("connect", None), ("relay", None)]),
    "beam": ("e06-08", [("connect", None), ("sample", None)]),
}

def run(port, username, password, case):
    endpoint=f"http://127.0.0.1:{port}"
    client=build_opener(ProxyHandler({}),HTTPCookieProcessor(CookieJar()))
    def post(path, value):
        data=json.dumps(value,ensure_ascii=False).encode("utf-8")
        request=Request(endpoint+path,data=data,headers={"Content-Type":"application/json"})
        with client.open(request,timeout=10) as response:
            return json.load(response)
    post("/api/teaching/login",{"username":username,"password":password})
    lab, steps=CASES[case]
    result = post("/api/iot/run", {"lab": lab, "actions": [{"op": op, "value": value} for op, value in steps]})
    if case == "environment-monitor":
        readings = [
            event["result"] for event in result["events"]
            if event["operation"] == "read_sensor" and event["ok"]
        ]
        if tuple(reading["sensor"] for reading in readings) != ENVIRONMENT_CHANNELS:
            raise RuntimeError("环境监控未读齐四个模拟通道")
        result["readings"] = readings
    if case == "agriculture-controls":
        snapshots = [event["result"]["actuators"] for event in result["events"]
                     if event["operation"] == "read_actuators" and event["ok"]]
        off = dict.fromkeys(AGRICULTURE_ACTUATORS, False)
        on = dict.fromkeys(AGRICULTURE_ACTUATORS, True)
        if snapshots != [off, on, off]:
            raise RuntimeError("农业执行器回读未验证全关、全开及关闭")
    return result

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("case",choices=CASES)
    parser.add_argument("--port",default=8790,type=int)
    parser.add_argument("--user",required=True)
    opts=parser.parse_args()
    result=run(opts.port,opts.user,getpass.getpass("门户密码："),opts.case)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if not result["complete"]:
        raise SystemExit(1)

if __name__=="__main__":
    main()

