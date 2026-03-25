# -*- coding: utf-8 -*-
from flask import Flask, request, jsonify, send_from_directory
import requests, re, json, os
from bs4 import BeautifulSoup

app = Flask(__name__, static_folder='static')

HEADERS = {
    'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
    'Accept-Language': 'zh-CN,zh;q=0.9',
    'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
}

PAN_TYPE = {2: '百度网盘', 3: '阿里云盘', 12: '夸克网盘', 15: '迅雷云盘', 28: '其他'}


def decode_fengba_nuxt(flat):
    """Directly navigate fengba's flat reference array to extract links."""
    # Structure: flat[3] = {hash_key: 4}, flat[4] = {code,message,data:7}
    # flat[7] = {total:8, links:9}, flat[8] = total, flat[9] = [link_indices...]
    try:
        # flat[7] has total and links indices
        inner = flat[7]  # {'total': 8, 'links': 9, ...}
        total_idx = inner['total']   # = 8
        links_idx = inner['links']   # = 9
        total = flat[total_idx]      # actual number
        link_indices = flat[links_idx]  # list of indices into flat
        return flat, total, link_indices
    except Exception as e:
        return flat, 0, []


def fetch_fengba(keyword, page=1):
    url = f'https://www.fengba.net/search/{requests.utils.quote(keyword)}'
    if page > 1:
        url += f'?page={page}'
    try:
        resp = requests.get(url, headers=HEADERS, timeout=10)
        resp.encoding = 'utf-8'
        html = resp.text
    except Exception as e:
        return [], 0, str(e)

    scripts = re.findall(r'<script[^>]*>(.*?)</script>', html, re.DOTALL)
    nuxt_raw = None
    for s in scripts:
        if 'ShallowReactive' in s and 'links' in s:
            nuxt_raw = s.strip()
            break

    if not nuxt_raw:
        return [], 0, 'no data'

    try:
        flat = json.loads(nuxt_raw)
    except Exception as e:
        return [], 0, f'json error: {e}'

    flat, total, link_indices = decode_fengba_nuxt(flat)
    if not link_indices:
        return [], total, 'no links'

    def get(idx):
        if isinstance(idx, int) and idx < len(flat):
            return flat[idx]
        return idx

    results = []
    for li in link_indices:
        item_dict = get(li)
        if not isinstance(item_dict, dict):
            continue
        title_raw = get(item_dict.get('title', ''))
        title = re.sub(r'<[^>]+>', '', str(title_raw))
        pan_type_id = get(item_dict.get('pan_type', 0))
        pan_name = PAN_TYPE.get(pan_type_id, '其他')
        file_num = get(item_dict.get('file_num', 0))
        total_size = get(item_dict.get('total_size', ''))
        create_time = get(item_dict.get('create_time', ''))
        resource_id = get(item_dict.get('id', ''))
        files_idx = item_dict.get('files', [])
        files_list = get(files_idx) if isinstance(files_idx, int) else files_idx
        file_names = []
        if isinstance(files_list, list):
            for f_idx in files_list:
                f_dict = get(f_idx)
                if isinstance(f_dict, dict):
                    name_raw = get(f_dict.get('name', ''))
                    name = re.sub(r'<[^>]+>', '', str(name_raw))
                    if name and name != 'None':
                        file_names.append(name)
        results.append({
            'title': title,
            'file_num': file_num,
            'total_size': total_size,
            'create_time': create_time,
            'pan_type': pan_name,
            'files': file_names[:5],
            'detail_url': f'https://www.fengba.net/resource/detail/{resource_id}',
            'id': resource_id,
        })

    return results, total, None


@app.route('/')
def index():
    return send_from_directory('static', 'index.html')


@app.route('/api/search')
def api_search():
    kw = request.args.get('q', '').strip()
    page = int(request.args.get('page', 1))
    if not kw:
        return jsonify({'error': '请输入关键词'}), 400
    results, total, err = fetch_fengba(kw, page)
    if err and not results:
        return jsonify({'error': err}), 500
    return jsonify({'results': results, 'total': total, 'page': page, 'keyword': kw})


if __name__ == '__main__':
    os.makedirs('static', exist_ok=True)
    print('启动阿泰爱学习服务器: http://localhost:5100')
    app.run(port=5100, debug=False)
