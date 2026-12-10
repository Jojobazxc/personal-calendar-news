"""Read-only export of this project's human/Codex dialogue, using only the stdlib.

Run from the repository root after the final answer has been written to the log:
    python scripts/export_ai_history.py
Additional stores: --codex-home PATH (repeatable). Never edits the input stores.
Approval-review sessions, tools, reasoning and system messages are excluded.
"""
import argparse
import hashlib
import json
import re
from pathlib import Path


def redact(text, project):
    for root in [str(project), str(project).replace('\\', '/'), str(project).replace('\\', '\\\\')]:
        text = text.replace(root, '[КОРЕНЬ ПРОЕКТА]')
    text = re.sub(r'(?i)[A-Z]:[/\\]+Users[/\\]+[^/\\\s)\]]+', '[ДОМАШНЯЯ ПАПКА]', text)
    text = re.sub(r'(?i)/(?:home|Users)/[^/\s)\]]+', '[ДОМАШНЯЯ ПАПКА]', text)
    text = re.sub(r'https?://[^\s/@]+:[^\s/@]+@', 'https://[УЧЁТНЫЕ ДАННЫЕ УДАЛЕНЫ]@', text)
    text = re.sub(r'(?i)\b(?:sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9_]{20,})\b', '[СЕКРЕТ УДАЛЁН]', text)
    text = re.sub(r'(?i)(Bearer\s+)[A-Za-z0-9._~+/-]{12,}', r'\1[СЕКРЕТ УДАЛЁН]', text)
    text = re.sub(r'(?i)((?:journal_profile|session_cookie|api_key|password|proxy_password)\s*[=:]\s*)[^\s;`\n]+', r'\1[ЗНАЧЕНИЕ УДАЛЕНО]', text)
    text = re.sub(r'(?i)\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b', '[ИДЕНТИФИКАТОР СКРЫТ]', text)
    text = text.replace('Родион', '[ИМЯ ПОЛЬЗОВАТЕЛЯ СКРЫТО]')
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--codex-home', type=Path, action='append', default=[])
    parser.add_argument('--output', type=Path, default=Path('docs/ai-history'))
    args = parser.parse_args()
    project = Path.cwd().resolve()
    output = args.output.resolve()
    if not output.is_relative_to(project) or output == project:
        raise SystemExit('Output must be a subdirectory of this repository')
    homes = {Path.home() / '.codex', *Path.home().glob('.codex*'), *args.codex_home}
    # Sandboxed Python can have a different home from the workspace owner.
    # Inspect only ancestor stores and still require an exact project cwd.
    for parent in project.parents:
        if (parent / '.codex').is_dir():
            homes.add(parent / '.codex')
            homes.update(parent.glob('.codex*'))
    homes = sorted(homes)
    sessions = []
    for home in homes:
        for folder in ['sessions', 'archived_sessions']:
            directory = home / folder
            if not directory.is_dir():
                continue
            for path in directory.rglob('*.jsonl'):
                try:
                    with path.open(encoding='utf-8') as stream:
                        meta = json.loads(next(stream))
                        cwd = meta.get('payload', {}).get('cwd', '')
                        if cwd.replace('\\', '/').lower() != str(project).replace('\\', '/').lower():
                            continue
                        rows = [json.loads(line) for line in stream if line.strip()]
                    messages = []
                    for row in rows:
                        p = row.get('payload', {})
                        if row.get('type') != 'response_item' or p.get('type') != 'message':
                            continue
                        role = p.get('role')
                        if role not in {'user', 'assistant'} or p.get('channel') in {'analysis', 'summary'}:
                            continue
                        body = '\n'.join(c.get('text', '') for c in p.get('content', []) if c.get('type') in {'input_text', 'output_text', 'text'})
                        if not body.strip() or body.startswith(('<environment_context>', '# AGENTS.md', '<turn_aborted>')):
                            continue
                        messages.append((row.get('timestamp', ''), role, body))
                    first_user = next((m[2] for m in messages if m[1] == 'user'), '')
                    if first_user.startswith('The following is the Codex agent history'):
                        continue
                    if messages:
                        sessions.append((meta.get('timestamp', ''), hashlib.sha256(path.read_bytes()).hexdigest(), messages))
                except (OSError, ValueError, StopIteration):
                    continue
    sessions.sort(key=lambda s: s[0])
    if not sessions:
        raise SystemExit('No matching dialogue found; existing exports were left unchanged')
    groups = []
    markers = [
        ('Основа проекта готова', 'Профиль'),
        ('Первый и второй этапы', 'Календарь и привычки'),
        ('Третий этап завершён', 'Развлекательные модули'),
        ('Четвёртый этап завершён', 'RSS-новости'),
        ('Пятый этап завершён', 'Рекомендации'),
        ('Провёл ручную проверку рекомендательной', 'Stage 6.1 — плавная адаптация'),
        ('Проверил обновлённую рекомендательную', 'Stage 6.2 — стабильные снимки и exploration'),
        ('Этап 6.2 завершён', 'Stage 7 — интерфейс'),
        ('Переходим к финальной фазе', 'Stage 8 — приёмка и подготовка к сдаче'),
    ]
    seen = set()
    for _, _, messages in sessions:
        for at, role, body in messages:
            signature = (at, role, body)
            if signature in seen:
                continue
            seen.add(signature)
            title = next((name for prefix, name in markers if role == 'user' and body.startswith(prefix)), None)
            if not groups or title:
                groups.append({'title': title or 'Начало разработки', 'messages': []})
            groups[-1]['messages'].append((at, role, redact(body, project)))
    output.mkdir(parents=True, exist_ok=True)
    links = []
    for number, group in enumerate(groups, 1):
        name = f'{number:02d}-dialogue.md'
        lines = [f'# {group["title"]}', '', 'Реальные сообщения; даты в UTC. Редакции приватных данных отмечены в квадратных скобках.', '']
        for at, role, body in group['messages']:
            lines += [f'## {at} — {"Пользователь" if role == "user" else "Codex"}', '', body, '']
        (output / name).write_text('\n'.join(lines).rstrip() + '\n', encoding='utf-8')
        links.append(f'- [{number:02d}. {group["title"]}]({name}) — {len(group["messages"])} сообщений.')
    readme = output / 'README.md'
    manual = 'ВСТАВЬТЕ_ССЫЛКУ_НА_ДИАЛОГ_CHATGPT'
    if readme.exists():
        previous = readme.read_text(encoding='utf-8')
        match = re.search(r'<!-- CHATGPT_LINK_START -->\n(.*?)\n<!-- CHATGPT_LINK_END -->', previous, re.S)
        if match:
            manual = match[1]
    lines = ['# История работы с AI', '',
             'Ниже — хронологический экспорт доступного диалога разработки в Codex. Это сообщения пользователя и видимые ответы инструмента, а не пересказ этапов.', '',
             *links, '', '## Диалог в ChatGPT', '', '<!-- CHATGPT_LINK_START -->', manual, '<!-- CHATGPT_LINK_END -->', '',
             'Первоначально обсуждение в ChatGPT велось в двух диалогах: основной — архитектура и разработка, следующий — финальные изменения интерфейса, сопоставление с ТЗ и Stage 8. При подготовке публикации пользователь сообщил, что перенёс обсуждение из случайно начатого второго диалога, и прямо попросил оставить одну предоставленную ссылку. Отдельный второй диалог не восстанавливался. Доступ к аккаунту и cookie не использовался; локальных экспортов ChatGPT нет.', '',
             '## Происхождение и полнота', '',
             'Проверены доступные каталоги сессий основного, второго и резервного локальных хранилищ Codex, включая `archived_sessions`, если такой каталог существует. Сессии отобраны по рабочей папке проекта. В двух дополнительных хранилищах совпадений по папке и уникальным названиям проекта не найдено. Служебные диалоги автоматической проверки разрешений исключены.', '',
             'Использованные AI-инструменты — Codex и ChatGPT. Доступный локальный диалог Codex приведён выше в хронологическом порядке. AI помогал с кодом, тестами, браузерными проверками и документацией; этапы и критерии приёмки задавал пользователь. Объём обсуждений ChatGPT указан со слов пользователя; их содержание не заменялось вымышленным экспортом.', '',
             'Не включены внутренние рассуждения, системные инструкции, выводы инструментов и технические события. Пути домашней папки, имя реального пользователя, UUID и потенциальные секреты отредактированы с явными пометками. Исходные журналы читались только для чтения и не изменялись.', '',
             '## Граница экспорта', '',
             f'Включены доступные сообщения до **{max(m[0] for g in groups for m in g["messages"])} UTC**. Сообщения после этой точки, в том числе завершающее подтверждение публикации, не заявляются частью экспорта. Результат публикации фиксируется в документации; бесконечный повторный экспорт не требуется.', '',
             'При необходимости вручную дополнить историю из локальных журналов запустите из корня проекта:', '',
             '```sh', 'python scripts/export_ai_history.py', '```', '',
             'Скрипт использует стандартную библиотеку Python, заново экспортирует только совпадающие по рабочей папке сообщения, сохраняет вручную добавленную ссылку между маркерами и не изменяет хранилища Codex. Для дополнительного хранилища используйте `--codex-home PATH`. После экспорта повторите проверку приватных данных перед публикацией.', '']
    readme.write_text('\n'.join(lines), encoding='utf-8')
    print(json.dumps({'sessions':len(sessions), 'dialogues':len(groups), 'messages':sum(len(g['messages']) for g in groups)}, ensure_ascii=True))


if __name__ == '__main__':
    main()
