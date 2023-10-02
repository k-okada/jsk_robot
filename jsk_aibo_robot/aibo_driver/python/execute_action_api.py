#!/usr/bin/env python
# -*- coding: utf-8 -*-

import json
import sys
import time
import urllib.request

headers = {
'Authorization': 'Bearer eyJhbGciOiJSUzI1NiIsInR5cCI6IkpXVCIsImtpZCI6IjExMSJ9.eyJzdWIiOiJkMjNjMzdhOC1kOTlkLTQwODAtOGUzNC1mODI1ZDg2NjIzZWEiLCJleHAiOjE2OTkxNzEwMTQsImlzcyI6Imh0dHBzOi8vcHVibGljLmFwaS5haWJvLmNvbSIsImF1ZCI6IjQ1LjU0NzA2MTA2NzUyMDgxOTIiLCJqdGkiOiJiODM2MDU2Ny0zM2MwLTRlOWYtYmVmYi1lY2Q2MjA1Yzc2MjMiLCJpYXQiOjE2OTEzOTUwMTR9.mtl-QaKdvBoH9W690N9WwmDxBqQDNtVr7c-Nv64gAIFj_a_kQ189ABsS7-7DW1ySkK_0RdGsCpESVJoUysE99EXhMxfepoakPBRXeqnNnEFhyPWQcGybJcQCIjQKVxDMcz3a0WfAbY9M0EenMxwGSYwsOazjl0iu9lnlr5-840EVtzQxfdoG6XUfMPJGHlW-y1laG_MFfD8DUs9Yb51hmOgeoeb7PaYXQztfWlnMkVclTDWLWbOOd-QKd4SdYaE-HdmOGdtwNgpHXnXH2s9ymHi7tGKNSiQpv47hoPQyaay0RPuDRPZH8zTGVzvJkRsiJGt0MJOQhF9iPq1X35BHYw',
}

BASE_PATH = 'https://public.api.aibo.com/v1'
DEVICE_ID = "66374d6e-c467-4e28-a0c4-6679a27eae63"
TIME_OUT_LIMIT = 30

def do_action(api_name, arguments):
    post_url = BASE_PATH + '/devices/' + DEVICE_ID + '/capabilities/' + api_name + '/execute'
    if arguments == "":
        data = "{}"
    else:
        data = '{"arguments":' + arguments + '}' 

    # POST API
    req = urllib.request.Request(post_url, data.encode(), headers=headers, method='POST')
    with urllib.request.urlopen(req) as res:
        response = res.read()
    post_result = json.loads(response)
    executionId = post_result["executionId"]

    # Get Result of API execution
    get_result_url = BASE_PATH + '/executions/' + executionId
    TimeOut = 0
    while True:
        req = urllib.request.Request(get_result_url, headers=headers, method='GET')
        with urllib.request.urlopen(req) as res:
            response = res.read()
        get_result = json.loads(response)
        get_status = get_result["status"]

        if get_status == "SUCCEEDED":
            print(get_result)
            break
        elif get_status == "FAILED":
            print(get_result)
            break

        TimeOut += 1
        if TimeOut > TIME_OUT_LIMIT:
            get_result = {"status":"TIMEOUT","result":None}
            print("Time out")
            break

        time.sleep(1)

    return get_result
    
if __name__ == '__main__':
    length = len(sys.argv)
    if length == 3:
        do_action(sys.argv[1], sys.argv[2])
    else :
        print("execute_action_api.py <action api name> <parameters>")
        exit(1)
