"""
B2B 销售客户搜索工具 - E2E 综合测试
测试所有 API 端点、CRUD 流程、边界条件、安全测试
"""

import asyncio
import httpx
import json
import sys
import io
import csv
import time

BASE_URL = "http://127.0.0.1:8000"

results = []
bugs = []


def record(test_id, name, status, detail="", request_data=None, response_data=None):
    results.append({
        "test_id": test_id,
        "name": name,
        "status": status,
        "detail": detail,
        "request": request_data,
        "response": response_data,
    })
    symbol = "✅" if status == "PASS" else "❌" if status == "FAIL" else "⚠️" if status == "WARN" else "⏭️"
    print(f"  {symbol} [{test_id}] {name}: {status} {detail}")


def report_bug(severity, endpoint, description):
    bugs.append({"severity": severity, "endpoint": endpoint, "description": description})
    print(f"  🐛 [{severity}] {endpoint} → {description}")


async def run_all_tests():
    async with httpx.AsyncClient(base_url=BASE_URL, timeout=30.0) as client:
        
        # ========== B1: 应用启动测试 ==========
        print("\n" + "="*60)
        print("B1: 应用启动测试")
        print("="*60)
        
        r = await client.get("/health")
        if r.status_code == 200 and r.json().get("status") == "ok":
            record("B1.1", "GET /health 健康检查", "PASS", f"status={r.status_code}", response_data=r.json())
        else:
            record("B1.1", "GET /health 健康检查", "FAIL", f"status={r.status_code}", response_data=r.json())
        
        r = await client.get("/")
        if r.status_code == 200 and "html" in r.headers.get("content-type", "").lower():
            html = r.text
            has_search = "搜索" in html or "search" in html.lower()
            record("B1.2", "GET / 搜索页面", "PASS" if has_search else "WARN",
                   f"status={r.status_code}, 含搜索内容={has_search}, HTML长度={len(html)}")
        else:
            record("B1.2", "GET / 搜索页面", "FAIL", f"status={r.status_code}")
        
        r = await client.get("/leads")
        if r.status_code == 200 and "html" in r.headers.get("content-type", "").lower():
            record("B1.3", "GET /leads 线索管理页面", "PASS", f"status={r.status_code}, HTML长度={len(r.text)}")
        else:
            record("B1.3", "GET /leads 线索管理页面", "FAIL", f"status={r.status_code}")
        
        r = await client.get("/dashboard")
        if r.status_code == 200 and "html" in r.headers.get("content-type", "").lower():
            record("B1.4", "GET /dashboard 看板页面", "PASS", f"status={r.status_code}, HTML长度={len(r.text)}")
        else:
            record("B1.4", "GET /dashboard 看板页面", "FAIL", f"status={r.status_code}")
        
        # ========== B2: 搜索API全流程测试 ==========
        print("\n" + "="*60)
        print("B2: 搜索API全流程测试")
        print("="*60)
        
        r = await client.post("/api/search/", json={"keywords": ["软件开发"], "limit": 5})
        if r.status_code == 200:
            data = r.json()
            record("B2.1", "POST /api/search/ 正常搜索", "PASS",
                   f"success={data.get('success')}, total={data.get('total')}",
                   request_data={"keywords": ["软件开发"], "limit": 5},
                   response_data={"success": data.get("success"), "total": data.get("total"), "msg": data.get("message")})
        else:
            record("B2.1", "POST /api/search/ 正常搜索", "FAIL",
                   f"status={r.status_code}", response_data=r.text[:500])
        
        r = await client.post("/api/search/", json={"keywords": [], "limit": 20})
        if r.status_code == 200:
            data = r.json()
            if not data.get("success") and "关键词" in data.get("message", ""):
                record("B2.2", "空关键词搜索", "PASS", f"正确返回错误: {data.get('message')}")
            else:
                record("B2.2", "空关键词搜索", "FAIL", f"应返回错误但返回: {data}")
                report_bug("MEDIUM", "POST /api/search/", "空关键词搜索未返回验证错误")
        else:
            record("B2.2", "空关键词搜索", "FAIL", f"status={r.status_code}")
        
        long_kw = "A" * 10000
        r = await client.post("/api/search/", json={"keywords": [long_kw], "limit": 20})
        if r.status_code in (200, 422):
            record("B2.3", "超长关键词搜索", "PASS" if r.status_code == 422 else "WARN",
                   f"status={r.status_code}")
        else:
            record("B2.3", "超长关键词搜索", "FAIL", f"status={r.status_code}")
        
        many_kws = [f"关键词{i}" for i in range(25)]
        r = await client.post("/api/search/", json={"keywords": many_kws, "limit": 20})
        if r.status_code == 422:
            record("B2.4", "超过20个关键词", "PASS", f"正确返回422验证错误")
        elif r.status_code == 200:
            data = r.json()
            if not data.get("success"):
                record("B2.4", "超过20个关键词", "WARN", f"返回200但标记失败: {data.get('message')}")
            else:
                record("B2.4", "超过20个关键词", "FAIL", "应拒绝超过20个关键词的请求")
                report_bug("MEDIUM", "POST /api/search/", "超过20个关键词未返回验证错误")
        else:
            record("B2.4", "超过20个关键词", "FAIL", f"status={r.status_code}")
        
        r = await client.post("/api/search/", json={"keywords": ["测试"], "limit": 200})
        if r.status_code == 200:
            record("B2.5", "limit超过100", "PASS", "应被截断为100")
        else:
            record("B2.5", "limit超过100", "FAIL", f"status={r.status_code}")
        
        r = await client.post("/api/search/", json={"keywords": ["测试"], "limit": 0})
        if r.status_code == 200:
            record("B2.6", "limit为0", "PASS", "应被截断为1")
        else:
            record("B2.6", "limit为0", "FAIL", f"status={r.status_code}")
        
        r = await client.post("/api/search/", json={"keywords": ["测试"], "limit": -5})
        if r.status_code in (200, 422):
            record("B2.7", "limit为负数", "PASS" if r.status_code == 422 else "WARN",
                   f"status={r.status_code}")
        else:
            record("B2.7", "limit为负数", "FAIL", f"status={r.status_code}")
        
        r = await client.post("/api/search/", json={"keywords": ["测试"], "platforms": ["nonexistent_platform"]})
        if r.status_code == 200:
            data = r.json()
            record("B2.8", "不存在的平台", "PASS",
                   f"success={data.get('success')}, total={data.get('total')}")
        else:
            record("B2.8", "不存在的平台", "FAIL", f"status={r.status_code}")
        
        r = await client.get("/api/search/platforms")
        if r.status_code == 200 and r.json().get("success"):
            platforms = r.json().get("data", [])
            record("B2.9", "GET /api/search/platforms", "PASS",
                   f"平台数={len(platforms)}, 名称={[p['name'] for p in platforms]}")
        else:
            record("B2.9", "GET /api/search/platforms", "FAIL", f"status={r.status_code}")
        
        r = await client.get("/api/search/all-platforms")
        if r.status_code == 200 and r.json().get("success"):
            all_p = r.json().get("data", [])
            record("B2.10", "GET /api/search/all-platforms", "PASS",
                   f"总平台数={len(all_p)}")
        else:
            record("B2.10", "GET /api/search/all-platforms", "FAIL", f"status={r.status_code}")
        
        # ========== B3: 线索管理CRUD测试 ==========
        print("\n" + "="*60)
        print("B3: 线索管理CRUD测试")
        print("="*60)
        
        company_id = None
        lead_id = None
        
        r = await client.post("/api/search/", json={"keywords": ["人工智能"], "limit": 3})
        if r.status_code == 200:
            data = r.json()
            if data.get("data") and len(data["data"]) > 0:
                company_id = data["data"][0].get("id")
                record("B3.0", "搜索获取company_id", "PASS", f"company_id={company_id}")
            else:
                record("B3.0", "搜索获取company_id", "WARN", f"搜索无结果，尝试直接插入")
        
        if not company_id:
            db = __import__("app.database", fromlist=["SessionLocal"]).SessionLocal()
            from app.models.company import Company
            c = Company(name="测试企业E2E", industry="软件", source_platform="test")
            db.add(c)
            db.commit()
            company_id = c.id
            db.close()
            record("B3.0", "直接插入测试企业", "PASS", f"company_id={company_id}")
        
        r = await client.post(f"/api/leads/{company_id}")
        if r.status_code == 200:
            data = r.json()
            record("B3.1", f"POST /api/leads/{company_id} 添加线索", "PASS",
                   f"success={data.get('success')}, message={data.get('message')}")
        else:
            record("B3.1", f"POST /api/leads/{company_id} 添加线索", "FAIL",
                   f"status={r.status_code}", response_data=r.text[:500])
        
        r = await client.get("/api/leads/")
        if r.status_code == 200 and r.json().get("success"):
            leads_data = r.json().get("data", [])
            if leads_data:
                lead_id = leads_data[0].get("id")
            record("B3.2", "GET /api/leads/ 线索列表", "PASS",
                   f"线索数={len(leads_data)}, lead_id={lead_id}")
        else:
            record("B3.2", "GET /api/leads/ 线索列表", "FAIL", f"status={r.status_code}")
        
        r = await client.get("/api/leads/kanban")
        if r.status_code == 200 and r.json().get("success"):
            kanban = r.json().get("data", {})
            record("B3.3", "GET /api/leads/kanban 看板视图", "PASS",
                   f"阶段数={len(kanban)}")
        else:
            record("B3.3", "GET /api/leads/kanban 看板视图", "FAIL", f"status={r.status_code}")
        
        if lead_id:
            r = await client.put(f"/api/leads/{lead_id}", json={"stage": "contacted"})
            if r.status_code == 200:
                record("B3.4", f"PUT /api/leads/{lead_id} 更新阶段", "PASS",
                       f"response={r.json()}")
            else:
                record("B3.4", f"PUT /api/leads/{lead_id} 更新阶段", "FAIL",
                       f"status={r.status_code}", response_data=r.text[:500])
            
            r = await client.put(f"/api/leads/{lead_id}", json={"stage": "invalid_stage"})
            if r.status_code == 400:
                record("B3.5", "PUT /api/leads/{id} 无效阶段名", "PASS", "正确返回400")
            else:
                record("B3.5", "PUT /api/leads/{id} 无效阶段名", "FAIL",
                       f"应返回400，实际={r.status_code}")
                report_bug("HIGH", f"PUT /api/leads/{lead_id}", f"无效阶段名未返回400，实际={r.status_code}")
        else:
            record("B3.4", "PUT /api/leads/{id} 更新阶段", "SKIP", "无lead_id")
            record("B3.5", "PUT /api/leads/{id} 无效阶段名", "SKIP", "无lead_id")
        
        r = await client.put("/api/leads/99999", json={"stage": "contacted"})
        if r.status_code == 404:
            record("B3.6", "PUT /api/leads/99999 不存在的lead_id", "PASS", "正确返回404")
        else:
            record("B3.6", "PUT /api/leads/99999 不存在的lead_id", "FAIL",
                   f"应返回404，实际={r.status_code}")
            report_bug("HIGH", "PUT /api/leads/99999", f"不存在的lead_id未返回404，实际={r.status_code}")
        
        if lead_id:
            r = await client.delete(f"/api/leads/{lead_id}")
            if r.status_code == 200:
                record("B3.7", f"DELETE /api/leads/{lead_id} 删除线索", "PASS",
                       f"response={r.json()}")
            else:
                record("B3.7", f"DELETE /api/leads/{lead_id} 删除线索", "FAIL",
                       f"status={r.status_code}")
            
            r = await client.post(f"/api/leads/{company_id}")
            if r.status_code == 200:
                record("B3.8", "重复添加线索(先删后加)", "PASS", f"response={r.json()}")
            else:
                record("B3.8", "重复添加线索(先删后加)", "FAIL", f"status={r.status_code}")
            
            r = await client.post(f"/api/leads/{company_id}")
            if r.status_code == 200:
                data = r.json()
                if not data.get("success") and "已存在" in data.get("message", ""):
                    record("B3.9", "重复添加已存在的线索", "PASS", f"正确返回: {data.get('message')}")
                else:
                    record("B3.9", "重复添加已存在的线索", "FAIL", f"应提示已存在: {data}")
                    report_bug("MEDIUM", f"POST /api/leads/{company_id}", "重复添加线索未返回'已存在'提示")
            else:
                record("B3.9", "重复添加已存在的线索", "FAIL", f"status={r.status_code}")
        else:
            record("B3.7", "DELETE /api/leads/{id} 删除线索", "SKIP", "无lead_id")
            record("B3.8", "重复添加线索", "SKIP", "无lead_id")
            record("B3.9", "重复添加已存在的线索", "SKIP", "无lead_id")
        
        # ========== B4: 批量搜索测试 ==========
        print("\n" + "="*60)
        print("B4: 批量搜索测试")
        print("="*60)
        
        csv_content = "keywords,location\n软件开发,北京\n人工智能,上海\n云计算,深圳\n"
        r = await client.post("/api/batch-search/", 
                             files={"file": ("test.csv", csv_content.encode("utf-8-sig"), "text/csv")},
                             data={"keywords_column": "keywords", "location_column": "location"})
        if r.status_code == 200:
            data = r.json()
            record("B4.1", "正常CSV批量搜索", "PASS",
                   f"success={data.get('success')}, total_batches={data.get('total_batches')}")
        else:
            record("B4.1", "正常CSV批量搜索", "FAIL",
                   f"status={r.status_code}", response_data=r.text[:500])
        
        empty_csv = ""
        r = await client.post("/api/batch-search/",
                             files={"file": ("empty.csv", empty_csv.encode("utf-8-sig"), "text/csv")},
                             data={"keywords_column": "keywords"})
        if r.status_code == 200:
            data = r.json()
            if not data.get("success"):
                record("B4.2", "空CSV文件", "PASS", f"正确返回错误: {data.get('message')}")
            else:
                record("B4.2", "空CSV文件", "WARN", f"返回成功但无数据: {data}")
        else:
            record("B4.2", "空CSV文件", "FAIL", f"status={r.status_code}")
        
        bad_csv = "this is not csv content {{{}}}"
        r = await client.post("/api/batch-search/",
                             files={"file": ("bad.csv", bad_csv.encode("utf-8"), "text/csv")},
                             data={"keywords_column": "keywords"})
        if r.status_code == 200:
            data = r.json()
            if not data.get("success"):
                record("B4.3", "格式错误的CSV", "PASS", f"正确返回错误: {data.get('message')}")
            else:
                record("B4.3", "格式错误的CSV", "WARN", f"应返回错误: {data}")
        else:
            record("B4.3", "格式错误的CSV", "FAIL", f"status={r.status_code}")
        
        txt_content = "not a csv"
        r = await client.post("/api/batch-search/",
                             files={"file": ("test.txt", txt_content.encode("utf-8"), "text/plain")})
        if r.status_code == 200:
            data = r.json()
            if not data.get("success") and "CSV" in data.get("message", ""):
                record("B4.4", "非CSV/Excel文件", "PASS", f"正确拒绝: {data.get('message')}")
            else:
                record("B4.4", "非CSV/Excel文件", "FAIL", f"应拒绝非CSV文件: {data}")
                report_bug("MEDIUM", "POST /api/batch-search/", "非CSV/Excel文件未被正确拒绝")
        else:
            record("B4.4", "非CSV/Excel文件", "FAIL", f"status={r.status_code}")
        
        # ========== B5: 导出功能测试 ==========
        print("\n" + "="*60)
        print("B5: 导出功能测试")
        print("="*60)
        
        r = await client.get("/api/export/csv")
        if r.status_code == 200:
            content_type = r.headers.get("content-type", "")
            has_bom = r.content[:3] == b'\xef\xbb\xbf'
            record("B5.1", "GET /api/export/csv 正常导出", "PASS",
                   f"content_type={content_type}, 有BOM={has_bom}, 大小={len(r.content)}")
        else:
            record("B5.1", "GET /api/export/csv 正常导出", "FAIL", f"status={r.status_code}")
        
        r = await client.get("/api/export/excel")
        if r.status_code == 200:
            content_type = r.headers.get("content-type", "")
            is_xlsx = "spreadsheetml" in content_type
            record("B5.2", "GET /api/export/excel 正常导出", "PASS" if is_xlsx else "WARN",
                   f"content_type={content_type}, 大小={len(r.content)}")
        else:
            data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
            if "openpyxl" in str(data.get("message", "")):
                record("B5.2", "GET /api/export/excel", "WARN", "未安装openpyxl")
            else:
                record("B5.2", "GET /api/export/excel 正常导出", "FAIL", f"status={r.status_code}")
        
        r = await client.get("/api/export/csv?stage=won")
        if r.status_code == 200:
            record("B5.3", "GET /api/export/csv?stage=won 按阶段导出", "PASS",
                   f"大小={len(r.content)}")
        else:
            record("B5.3", "GET /api/export/csv?stage=won 按阶段导出", "FAIL", f"status={r.status_code}")
        
        # ========== B6: 其他API端点测试 ==========
        print("\n" + "="*60)
        print("B6: 其他API端点测试")
        print("="*60)
        
        r = await client.get("/api/dashboard/stats")
        if r.status_code == 200 and r.json().get("success"):
            data = r.json()
            record("B6.1", "GET /api/dashboard/stats", "PASS",
                   f"companies={data.get('companies')}, leads={data.get('leads')}, searches={data.get('searches')}")
        else:
            record("B6.1", "GET /api/dashboard/stats", "FAIL", f"status={r.status_code}")
        
        r = await client.get("/api/analytics/funnel")
        if r.status_code == 200:
            record("B6.2", "GET /api/analytics/funnel", "PASS", f"response={r.json()}")
        else:
            record("B6.2", "GET /api/analytics/funnel", "FAIL", f"status={r.status_code}")
        
        r = await client.get("/api/notifications/")
        if r.status_code == 200 and r.json().get("success"):
            data = r.json()
            record("B6.3", "GET /api/notifications/", "PASS",
                   f"count={data.get('count')}")
        else:
            record("B6.3", "GET /api/notifications/", "FAIL", f"status={r.status_code}")
        
        r = await client.post("/api/recommendation/by-profile",
                             json={"industry": "软件", "limit": 5})
        if r.status_code == 200:
            record("B6.4", "POST /api/recommendation/by-profile", "PASS",
                   f"response={r.json()}")
        elif r.status_code in (500, 400):
            record("B6.4", "POST /api/recommendation/by-profile", "WARN",
                   f"可能因无LLM后端失败: status={r.status_code}")
        else:
            record("B6.4", "POST /api/recommendation/by-profile", "FAIL",
                   f"status={r.status_code}")
        
        if company_id:
            r = await client.post("/api/outreach/email",
                                 json={"company_id": company_id, "product_desc": "企业管理软件", "tone": "professional"})
            if r.status_code == 200:
                record("B6.5", "POST /api/outreach/email", "PASS", f"response keys={list(r.json().keys())}")
            elif r.status_code in (400, 500):
                data = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
                record("B6.5", "POST /api/outreach/email", "WARN",
                       f"可能因无LLM后端失败: status={r.status_code}, detail={data.get('detail', '')[:100]}")
            else:
                record("B6.5", "POST /api/outreach/email", "FAIL", f"status={r.status_code}")
        
        r = await client.get("/api/outreach/effectiveness")
        if r.status_code == 200:
            record("B6.6", "GET /api/outreach/effectiveness", "PASS", f"response={r.json()}")
        else:
            record("B6.6", "GET /api/outreach/effectiveness", "FAIL", f"status={r.status_code}")
        
        r = await client.get("/api/monitor/watchlist")
        if r.status_code == 200:
            record("B6.7", "GET /api/monitor/watchlist", "PASS", f"response={r.json()}")
        else:
            record("B6.7", "GET /api/monitor/watchlist", "FAIL", f"status={r.status_code}")
        
        r = await client.get("/api/triggers/")
        if r.status_code == 200:
            record("B6.8", "GET /api/triggers/", "PASS", f"response={r.json()}")
        else:
            record("B6.8", "GET /api/triggers/", "FAIL", f"status={r.status_code}")
        
        r = await client.get("/api/notifications/unread-count")
        if r.status_code == 200:
            record("B6.9", "GET /api/notifications/unread-count", "PASS", f"response={r.json()}")
        else:
            record("B6.9", "GET /api/notifications/unread-count", "FAIL", f"status={r.status_code}")
        
        r = await client.get("/api/analytics/conversion-rates")
        if r.status_code == 200:
            record("B6.10", "GET /api/analytics/conversion-rates", "PASS")
        else:
            record("B6.10", "GET /api/analytics/conversion-rates", "FAIL", f"status={r.status_code}")
        
        r = await client.get("/api/insight/industry")
        if r.status_code == 200:
            record("B6.11", "GET /api/insight/industry", "PASS")
        else:
            record("B6.11", "GET /api/insight/industry", "FAIL", f"status={r.status_code}")
        
        # ========== B7: 前端页面交互测试 ==========
        print("\n" + "="*60)
        print("B7: 前端页面交互测试")
        print("="*60)
        
        r = await client.get("/")
        html = r.text
        checks = {
            "有DOCTYPE": "<!DOCTYPE" in html or "<!doctype" in html,
            "有html标签": "<html" in html,
            "有head标签": "<head" in html,
            "有body标签": "<body" in html,
            "有搜索表单": "form" in html.lower() or "search" in html.lower(),
            "有JavaScript": "<script" in html,
            "有CSS": "<style" in html or ".css" in html,
        }
        for check_name, check_result in checks.items():
            record("B7.1", f"搜索页面HTML - {check_name}", "PASS" if check_result else "FAIL",
                   str(check_result))
        
        r = await client.get("/leads")
        html = r.text
        checks = {
            "有DOCTYPE": "<!DOCTYPE" in html or "<!doctype" in html,
            "有线索管理内容": "线索" in html or "lead" in html.lower(),
            "有JavaScript": "<script" in html,
        }
        for check_name, check_result in checks.items():
            record("B7.2", f"线索管理页面 - {check_name}", "PASS" if check_result else "FAIL",
                   str(check_result))
        
        r = await client.get("/dashboard")
        html = r.text
        checks = {
            "有DOCTYPE": "<!DOCTYPE" in html or "<!doctype" in html,
            "有看板内容": "看板" in html or "dashboard" in html.lower(),
            "有JavaScript": "<script" in html,
        }
        for check_name, check_result in checks.items():
            record("B7.3", f"看板页面 - {check_name}", "PASS" if check_result else "FAIL",
                   str(check_result))
        
        r = await client.get("/static/")
        record("B7.4", "静态资源目录", "PASS" if r.status_code in (200, 404) else "FAIL",
               f"status={r.status_code}")
        
        # ========== B8: 模拟真人使用流程 ==========
        print("\n" + "="*60)
        print("B8: 模拟真人使用流程")
        print("="*60)
        
        r = await client.get("/")
        record("B8.1", "1.打开搜索页面", "PASS" if r.status_code == 200 else "FAIL",
               f"status={r.status_code}")
        
        r = await client.post("/api/search/", json={"keywords": ["人工智能"], "limit": 5})
        search_data = r.json() if r.status_code == 200 else {}
        record("B8.2", "2.搜索'人工智能'行业", "PASS" if r.status_code == 200 else "FAIL",
               f"total={search_data.get('total', 'N/A')}")
        
        flow_company_id = None
        flow_lead_id = None
        if search_data.get("data") and len(search_data["data"]) > 0:
            flow_company_id = search_data["data"][0].get("id")
            record("B8.3", "3.查看搜索结果", "PASS",
                   f"第一条: {search_data['data'][0].get('name', 'N/A')}")
        else:
            if company_id:
                flow_company_id = company_id
            record("B8.3", "3.查看搜索结果", "WARN", "搜索无结果，使用已有company_id")
        
        if flow_company_id:
            r = await client.post(f"/api/leads/{flow_company_id}")
            if r.status_code == 200:
                record("B8.4", "4.添加到线索", "PASS", f"response={r.json()}")
            else:
                record("B8.4", "4.添加到线索", "FAIL", f"status={r.status_code}")
            
            r = await client.get("/api/leads/")
            if r.status_code == 200:
                leads = r.json().get("data", [])
                for lead in leads:
                    if lead.get("company_id") == flow_company_id:
                        flow_lead_id = lead.get("id")
                        break
                record("B8.5", "5.在线索管理中查看", "PASS",
                       f"找到lead_id={flow_lead_id}")
            else:
                record("B8.5", "5.在线索管理中查看", "FAIL", f"status={r.status_code}")
            
            if flow_lead_id:
                r = await client.put(f"/api/leads/{flow_lead_id}",
                                    json={"stage": "contacted", "notes": "已电话联系"})
                record("B8.6", "6.更新线索阶段→联系中", "PASS" if r.status_code == 200 else "FAIL",
                       f"status={r.status_code}")
            else:
                record("B8.6", "6.更新线索阶段", "SKIP", "无lead_id")
            
            r = await client.get("/api/leads/kanban")
            record("B8.7", "7.查看看板视图", "PASS" if r.status_code == 200 else "FAIL",
                   f"status={r.status_code}")
            
            r = await client.get("/api/export/csv")
            record("B8.8", "8.导出数据(CSV)", "PASS" if r.status_code == 200 else "FAIL",
                   f"status={r.status_code}, 大小={len(r.content)}")
            
            r = await client.get("/api/notifications/")
            record("B8.9", "9.检查通知", "PASS" if r.status_code == 200 else "FAIL",
                   f"status={r.status_code}")
        else:
            for i in range(4, 10):
                record(f"B8.{i}", f"{i}.后续步骤", "SKIP", "无company_id")
        
        # ========== B9: 边界条件和异常输入测试 ==========
        print("\n" + "="*60)
        print("B9: 边界条件和异常输入测试")
        print("="*60)
        
        r = await client.post("/api/search/", json={"keywords": ["'; DROP TABLE companies;--"]})
        if r.status_code == 200:
            data = r.json()
            record("B9.1", "SQL注入尝试", "PASS",
                   f"未崩溃, success={data.get('success')}")
        else:
            record("B9.1", "SQL注入尝试", "FAIL", f"status={r.status_code}")
        
        r = await client.post("/api/search/", json={"keywords": ["<script>alert(1)</script>"]})
        if r.status_code == 200:
            data = r.json()
            has_script_in_response = "<script>" in json.dumps(data)
            if has_script_in_response:
                record("B9.2", "XSS尝试", "FAIL", "响应中包含未转义的script标签")
                report_bug("CRITICAL", "POST /api/search/", "XSS: 响应中包含未转义的<script>标签")
            else:
                record("B9.2", "XSS尝试", "PASS", "响应中无未转义的script标签")
        else:
            record("B9.2", "XSS尝试", "FAIL", f"status={r.status_code}")
        
        r = await client.post("/api/search/", json={"keywords": ["A" * 5000]})
        record("B9.3", "超长字符串关键词", "PASS" if r.status_code in (200, 422) else "FAIL",
               f"status={r.status_code}")
        
        special_chars = ["!@#$%^&*()", "中文+English", "🎉🚀💻", "null", "undefined", "NaN"]
        for i, char in enumerate(special_chars):
            r = await client.post("/api/search/", json={"keywords": [char]})
            record(f"B9.4.{i}", f"特殊字符: {char[:20]}", "PASS" if r.status_code == 200 else "FAIL",
                   f"status={r.status_code}")
        
        r = await client.put("/api/leads/-1", json={"stage": "new"})
        record("B9.5", "负数ID lead", "PASS" if r.status_code in (400, 404, 422) else "FAIL",
               f"status={r.status_code}")
        
        r = await client.post("/api/leads/abc", json={})
        record("B9.6", "非数字ID", "PASS" if r.status_code == 422 else "FAIL",
               f"status={r.status_code}")
        
        r = await client.post("/api/search/", json={})
        record("B9.7", "空请求体搜索", "PASS" if r.status_code == 422 else "FAIL",
               f"status={r.status_code}")
        
        r = await client.post("/api/search/", json={"keywords": None})
        record("B9.8", "keywords为null", "PASS" if r.status_code == 422 else "FAIL",
               f"status={r.status_code}")
        
        r = await client.delete("/api/leads/0")
        record("B9.9", "删除ID=0的线索", "PASS" if r.status_code in (400, 404) else "FAIL",
               f"status={r.status_code}")
        
        r = await client.post("/api/leads/999999")
        record("B9.10", "添加不存在企业到线索", "PASS" if r.status_code == 404 else "FAIL",
               f"status={r.status_code}, response={r.text[:200]}")
        
        r = await client.post("/api/search/", json={"keywords": ["测试"], "limit": "abc"})
        record("B9.11", "limit为非数字", "PASS" if r.status_code == 422 else "FAIL",
               f"status={r.status_code}")
        
        # 清理测试数据
        if flow_lead_id:
            await client.delete(f"/api/leads/{flow_lead_id}")


def print_report():
    print("\n\n" + "="*80)
    print("📊 E2E 测试报告")
    print("="*80)
    
    total = len(results)
    passed = sum(1 for r in results if r["status"] == "PASS")
    failed = sum(1 for r in results if r["status"] == "FAIL")
    warned = sum(1 for r in results if r["status"] == "WARN")
    skipped = sum(1 for r in results if r["status"] == "SKIP")
    
    print(f"\n📈 总计: {total} 项测试")
    print(f"  ✅ 通过: {passed}")
    print(f"  ❌ 失败: {failed}")
    print(f"  ⚠️  警告: {warned}")
    print(f"  ⏭️  跳过: {skipped}")
    print(f"  📊 通过率: {passed/total*100:.1f}%" if total > 0 else "")
    
    if failed > 0:
        print(f"\n❌ 失败项详情:")
        for r in results:
            if r["status"] == "FAIL":
                print(f"  [{r['test_id']}] {r['name']}: {r['detail']}")
    
    if warned > 0:
        print(f"\n⚠️  警告项详情:")
        for r in results:
            if r["status"] == "WARN":
                print(f"  [{r['test_id']}] {r['name']}: {r['detail']}")
    
    if bugs:
        print(f"\n🐛 发现的Bug ({len(bugs)}个):")
        for bug in bugs:
            print(f"  [{bug['severity']}] {bug['endpoint']} → {bug['description']}")
    else:
        print(f"\n✅ 未发现严重Bug")
    
    print("\n" + "="*80)


if __name__ == "__main__":
    asyncio.run(run_all_tests())
    print_report()
