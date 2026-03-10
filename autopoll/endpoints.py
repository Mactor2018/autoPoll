"""
PollEverywhere API 端点定义。

所有端点 URL 使用 str.format() 占位符，在运行时替换实际值。
"""

ENDPOINTS = {
    # 主页
    'home': 'https://pollev.com/{host}',

    # CSRF Token
    'csrf': 'https://pollev.com/proxy/api/csrf_token?_={timestamp}',

    # 用户名/密码登录（备用）
    'login': 'https://pollev.com/proxy/api/sessions',

    # Firehose 认证 —— 获取 firehose token 和验证登录状态
    'firehose_auth': (
        'https://pollev.com/proxy/api/users/{host}/'
        'registration_info?_={timestamp}'
    ),

    # Firehose 轮询 —— 检查当前活跃 poll（带 token）
    'firehose_with_token': (
        'https://firehose-production.polleverywhere.com/users/{host}/activity/'
        'current.json?firehose_token={token}&last_message_sequence=0&_={timestamp}'
    ),

    # Firehose 轮询 —— 检查当前活跃 poll（无 token）
    'firehose_no_token': (
        'https://firehose-production.polleverywhere.com/users/{host}/activity/'
        'current.json?last_message_sequence=0&_={timestamp}'
    ),

    # 获取 poll 选项详情
    'poll_data': (
        'https://pollev.com/proxy/api/participant/'
        'multiple_choice_polls/{uid}?include=collection'
    ),

    # 提交投票
    'respond_to_poll': (
        'https://pollev.com/proxy/api/participant/'
        'multiple_choice_polls/{uid}/results'
    ),

    # 查看已提交的投票
    'check_responses': (
        'https://pollev.com/proxy/my/results?permalinks%5B%5D={uid}&'
        'per_page=500&include_archived=false&_={timestamp}'
    ),

    # 清除投票
    'clear_responses': 'https://pollev.com/proxy/api/results/{id}',
}
