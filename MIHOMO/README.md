[⬅️ В основной репозиторий](../README.md)

# 🚀 Mihomo (Clash Meta) — Маршрутизация и Rule-Sets

Набор правил и готовых конфигураций для ядра [Mihomo](https://github.com/MetaCubeX/mihomo) (Clash.Meta), оптимизированный для пользователей из РФ и Беларуси.

Все списки скомпилированы в бинарный формат **MRS** (*Mihomo Rule-Set*, бинарное дерево radix-tree/protobuf), загружаются ядром за миллисекунды и практически не потребляют оперативную память.

---

## 📂 Файлы в этой директории

| Файл | Назначение |
| :--- | :--- |
| [`default.yaml`](default.yaml) | Полный рабочий конфиг с DNS, сниффером, группами прокси и правилами. Подходит для ПК и клиентов (Mihomo Party, Clash Verge Rev, Flclash). |
| [`template_remnawave.yaml`](template_remnawave.yaml) | Шаблон для панели [Remnawave](https://docs.rw) (**Subscription ➔ Templates**). |
| [`template_whitelist.yaml`](template_whitelist.yaml) | Шаблон режима высокой автономии (Белый список критической инфраструктуры) для [Remnawave](https://docs.rw). |
| [`template_3x-ui.yaml`](template_3x-ui.yaml) | Шаблон для панели [3x-ui](https://github.com/hydraponique/3x-ui) со встроенной маршрутизацией. |
| [`games.yaml`](games.yaml) | Список процессов популярных сетевых игр и лаунчеров (Steam, Epic, Riot, EFT, CS2, GTA RP, античиты). |
| [`ru-apps.yaml`](ru-apps.yaml) | Правила `PROCESS-NAME` для Android и источник исключений из VPN. |
| [`ru-apps-windows.yaml`](ru-apps-windows.yaml) | Windows: прямые подключения по имени или пути процесса после доменных правил. |
| [`torrent-clients.yaml`](torrent-clients.yaml) | Список процессов торрент-клиентов для исключения из проксирования. |

---

## Windows: правила процессов

В `default`, `template_remnawave` и `template_3x-ui` правило `RULE-SET,ru-apps-windows,DIRECT` действует, только если Mihomo определил процесс и не сработало более раннее правило. Это не исключение из TUN. Список обновляется раз в сутки.

В списке MAX, VK Мессенджер, Яндекс Диск, Музыка и Телемост, лаунчеры VK Play и Lesta, Контур.Плагин, СБИС Плагин и клиенты 1С:Предприятия 8. Сайты в браузере и сами игры под эти правила не попадают. Для общих имён проверяется путь: нестандартная установка может не совпасть, а старый клиент MY.GAMES в той же папке `AppData\Local\GameCenter` неотличим от VK Play.

## Android: два уровня маршрутизации

В `ru-apps.yaml` имена пакетов чувствительны к регистру. До строки `  # PROCESS-ONLY` находятся приложения, весь трафик которых может идти мимо VPN. Только эта часть попадает в `INCY/ru-apps.txt` и `tun.exclude-package` шаблона Remnawave. В таком режиме даже доменные правила VPN и блокировки не применяются. После обновления списка переподключите VPN.

Ниже границы — только правила процесса. Весь файл используется как `RULE-SET,ru-apps,DIRECT` в обычных профилях Mihomo: правила доменов выше по списку имеют приоритет. В RELOCANT этот набор, наоборот, направлен в прокси РФ. Список не содержит процессов Windows и не управляет приложениями iOS.

Обычный Яндекс Браузер и Lite в список не входят. Корпоративный браузер учитывается только по имени процесса. Для Android TV сохранено прежнее исключение: в профиле с полным обходом все сайты в `com.yandex.browser.tv` открываются вне VPN.

Каждый понедельник в 06:37 UTC [Audit Android ru-apps](../.github/workflows/audit-ru-apps.yml) сравнивает [Lanakod](https://github.com/Lanakod/russian-android-apps), [sh1shd](https://github.com/sh1shd/russia-apps-list) и [ChaMi](https://github.com/chami-vpn/chami-rules). Отчёт в Actions → Summary, без автодобавления. Для локальной проверки нужен OpenSSL в PATH: `python -m scripts.audit_ru_apps`.

Проверьте издателя и назначение приложения. Новое правило `  - PROCESS-NAME,имя.пакета` добавляйте в конец файла, выше границы — только при необходимости полного обхода. Из корня репозитория запустите `python scripts/sync_ru_apps.py` и `python -m unittest discover tests` с зависимостями из `requirements.txt`. Границу не удаляйте и не сортируйте секции вместе.

## ⚡ Модульная вставка (в существующий конфиг)

Если у вас уже настроен Mihomo (есть рабочие ноды или подписка) и вы хотите просто подключить правила маршрутизации без усложнения конфигурации:

### 1. Добавьте `rule-providers`

```yaml
rule-providers:
  # Системные и RU-исключения
  private-domains:
    type: http
    behavior: domain
    format: mrs
    url: https://cdn.jsdelivr.net/gh/mvrvntn/routing@release/mihomo/private.mrs
    path: ./ruleset/geosite-private.mrs
    interval: 2592000

  category-ru:
    type: http
    behavior: domain
    format: mrs
    url: https://cdn.jsdelivr.net/gh/mvrvntn/routing@release/mihomo/category-ru.mrs
    path: ./ruleset/category-ru.mrs
    interval: 86400

  whitelist:
    type: http
    behavior: domain
    format: mrs
    url: https://cdn.jsdelivr.net/gh/mvrvntn/routing@release/mihomo/whitelist.mrs
    path: ./ruleset/whitelist.mrs
    interval: 86400

  whitelist-ips:
    type: http
    behavior: ipcidr
    format: mrs
    url: https://cdn.jsdelivr.net/gh/mvrvntn/routing@release/mihomo/whitelist-ip.mrs
    path: ./ruleset/geoip-whitelist.mrs
    interval: 86400

  direct-ips:
    type: http
    behavior: ipcidr
    format: mrs
    url: https://cdn.jsdelivr.net/gh/mvrvntn/routing@release/mihomo/direct.mrs
    path: ./ruleset/direct-ips.mrs
    interval: 86400

  # Блокировка рекламы и телеметрии
  category-ads:
    type: http
    behavior: domain
    format: mrs
    url: https://cdn.jsdelivr.net/gh/mvrvntn/routing@release/mihomo/category-ads.mrs
    path: ./ruleset/category-ads.mrs
    interval: 86400

  win-spy:
    type: http
    behavior: domain
    format: mrs
    url: https://cdn.jsdelivr.net/gh/mvrvntn/routing@release/mihomo/win-spy.mrs
    path: ./ruleset/win-spy.mrs
    interval: 86400

  # Торренты (домены и клиенты)
  torrent-domains:
    type: http
    behavior: domain
    format: mrs
    url: https://cdn.jsdelivr.net/gh/mvrvntn/routing@release/mihomo/torrent.mrs
    path: ./ruleset/torrent-domains.mrs
    interval: 86400

  torrent-clients:
    type: http
    behavior: classical
    format: yaml
    url: https://cdn.jsdelivr.net/gh/mvrvntn/routing@release/mihomo/torrent-clients.yaml
    path: ./ruleset/torrent-clients.yaml
    interval: 86400

  # Сервисы через Прокси
  youtube:
    type: http
    behavior: domain
    format: mrs
    url: https://cdn.jsdelivr.net/gh/mvrvntn/routing@release/mihomo/youtube.mrs
    path: ./ruleset/youtube.mrs
    interval: 86400

  discord:
    type: http
    behavior: domain
    format: mrs
    url: https://cdn.jsdelivr.net/gh/mvrvntn/routing@release/mihomo/discord.mrs
    path: ./ruleset/discord.mrs
    interval: 86400

  discord-ip:
    type: http
    behavior: ipcidr
    format: mrs
    url: https://cdn.jsdelivr.net/gh/mvrvntn/routing@release/mihomo/discord-ip.mrs
    path: ./ruleset/discord-ip.mrs
    interval: 86400

  telegram:
    type: http
    behavior: domain
    format: mrs
    url: https://cdn.jsdelivr.net/gh/mvrvntn/routing@release/mihomo/telegram.mrs
    path: ./ruleset/telegram.mrs
    interval: 86400

  telegram-ip:
    type: http
    behavior: ipcidr
    format: mrs
    url: https://cdn.jsdelivr.net/gh/mvrvntn/routing@release/mihomo/telegram-ip.mrs
    path: ./ruleset/telegram-ip.mrs
    interval: 86400

  ai:
    type: http
    behavior: domain
    format: mrs
    url: https://cdn.jsdelivr.net/gh/mvrvntn/routing@release/mihomo/ai.mrs
    path: ./ruleset/ai.mrs
    interval: 86400

  category-geoblock-ru:
    type: http
    behavior: domain
    format: mrs
    url: https://cdn.jsdelivr.net/gh/mvrvntn/routing@release/mihomo/category-geoblock-ru.mrs
    path: ./ruleset/category-geoblock-ru.mrs
    interval: 86400
```

### 2. Замените секцию `rules`

*(Замените `PROXY` на название вашей прокси-группы)*:

```yaml
rules:
  # Приватные адреса и локальные сети — напрямую
  - RULE-SET,private-domains,DIRECT
  - IP-CIDR,10.0.0.0/8,DIRECT,no-resolve
  - IP-CIDR,172.16.0.0/12,DIRECT,no-resolve
  - IP-CIDR,192.168.0.0/16,DIRECT,no-resolve
  - IP-CIDR,127.0.0.0/8,DIRECT,no-resolve
  - IP-CIDR,::/0,REJECT-DROP,no-resolve

  # Дроп QUIC (UDP 443) — ускорение YouTube и устранение буферизации
  - AND,((NETWORK,UDP),(DST-PORT,443)),REJECT-DROP

  # Блокировка рекламы и телеметрии
  - RULE-SET,category-ads,REJECT-DROP
  - RULE-SET,win-spy,REJECT-DROP

  # Торренты — напрямую
  - RULE-SET,torrent-domains,DIRECT
  - RULE-SET,torrent-clients,DIRECT

  # Проксируемые сервисы
  - RULE-SET,youtube,PROXY
  - RULE-SET,discord,PROXY
  - RULE-SET,discord-ip,PROXY,no-resolve
  - RULE-SET,telegram,PROXY
  - RULE-SET,telegram-ip,PROXY,no-resolve
  - RULE-SET,ai,PROXY
  - RULE-SET,category-geoblock-ru,PROXY

  # Прямой доступ (РФ домены, Белый список и валидированные RU IP)
  - RULE-SET,category-ru,DIRECT
  - RULE-SET,whitelist,DIRECT
  - RULE-SET,whitelist-ips,DIRECT
  - RULE-SET,direct-ips,DIRECT

  # Всё остальное зарубежное — в прокси
  - MATCH,PROXY
```

---

## 🛠 Особенности работы с базами

* **Очистка пулов маршрутизации:** База `direct.mrs` формируется каждую ночь. Из пула российских провайдеров автоматически исключаются конфликтные и недоступные подсети по данным сетевой телеметрии. В результате роутер не перегружает оперативную память избыточными префиксами.
* **DNS Bootstrap:** В параметрах `default-nameserver` и `proxy-server-nameserver` используются прямые IP (`77.88.8.8`, `8.8.8.8`), что предотвращает цикл резолва (дедлок) до установки защищенного соединения.
* **Nameserver Policy:** Домены `.ru`, `.рф` и сервисы Белого списка резолвятся напрямую через Яндекс.DNS (`77.88.8.8`) без лишних капч и проверок.

---

## 💡 Предложить домен
Если сервис работает некорректно или требует изменения маршрута — отправьте заявку через **[📋 Форму запроса домена](https://github.com/mvrvntn/routing/issues/new?template=domain_request.yml)**.

---

## 🤝 Поддержка проекта

* 🚀 **[Проект «коридор»](https://tinyurl.com/koridor-start)** — сервис защищенного соединения, сетевой оптимизации и раздельного туннелирования.
* **Разработка:** [ristavor](https://github.com/ristavor)
* **Благодарности:** [hydraponique](https://github.com/hydraponique) & [fatyzzz](https://github.com/fatyzzz)
* **Сообщество проекта в Telegram:** [t.me/vpnrouting](https://t.me/vpnrouting)
* **USDT TRC20 авторам оригинала:** `TMu3N2ZjK5omJ7n3WAj5MNCSM5querBXsR`
