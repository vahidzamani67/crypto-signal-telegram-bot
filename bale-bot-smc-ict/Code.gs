/**
 * ربات بله‌ی هاشم — تحلیل بازار کریپتو (@Hashemfanvahidbot) — نسخه‌ی Google Apps Script
 *
 * نسخه‌ی جدا‌ی SMC/ICT: تصمیم خرید/فروش/صبر کن با دلیل کوتاه فارسی
 * روی خود چارت (شکست ساختار، اوردربلاک، نقدینگی). دیپلوی با وحید است.
 * پورت وفادار نسخه‌ی پایتون (app/strategy.py, app/market.py, app/handlers.py):
 * - استراتژی سقف/کف روزانه: کف و سقف کندل روزانه‌ی تکمیل‌شده‌ی قبلی،
 *   جهت مارکت در تایم‌فریم ۱ ساعته (صعودی/رنج/نزولی)، حرکت ۱۵ دقیقه
 *   (به سمت سقف/کف/خنثی) و تصمیم بای/سل/صبر بدون ورود بر خلاف جهت مارکت.
 * - جست‌وجوی ارز، واچ‌لیست شخصی، اسکن استراتژی و هشدار قیمت.
 * - داده از API عمومی بایننس (بدون کلید) با مسیر جایگزین
 *   data-api.binance.vision وقتی api.binance.com پاسخ نمی‌دهد (HTTP 451).
 * - ذخیره‌سازی با PropertiesService: برای هر کاربر یک JSON شامل
 *   واچ‌لیست و هشدارها. نیازی به ساخت شیت نیست.
 * - توکن ربات فقط از Script Properties خوانده می‌شود (BALE_BOT_TOKEN) و
 *   هرگز داخل کد نوشته نمی‌شود.
 * - API بله: https://tapi.bale.ai/bot<token>/METHOD
 * - تفاوت‌های بله با تلگرام: پارامتر parse_mode پشتیبانی نمی‌شود و متن
 *   همیشه Markdown رندر می‌شود (پس parse_mode ارسال نمی‌کنیم)؛ در
 *   setMyCommands هم scope و language_code پشتیبانی نمی‌شوند و فقط
 *   فهرست ساده‌ی دستورها ثبت می‌شود.
 *
 * خروجی /strategy همراه عکس چارت کندلی ۱۵ دقیقه ارسال می‌شود
 * (سرویس Charts خود Apps Script؛ سقف/کف روزانه در عنوان چارت و
 * بازه‌ی محور قیمت دیده می‌شوند، چون چارت ترکیبی کندل+خط ندارد).
 * دستورهای /signal، /watchlist، /history و گزارش روزانه هم در این نسخه
 * نیستند؛ تمرکز روی استراتژی سقف/کف روزانه است.
 *
 * راه‌اندازی: فایل README.md همین پوشه را ببینید. خلاصه: BALE_BOT_TOKEN را در
 * Script Properties بگذارید، به‌صورت Web App دیپلوی کنید، آدرس وب‌اپ را
 * در WEBHOOK_URL بگذارید و تابع setup() را یک بار اجرا کنید.
 */

// ---------------------------------------------------------------------------
// ثابت‌ها
// ---------------------------------------------------------------------------

var BINANCE_BASE_URLS = [
  'https://api.binance.com/api/v3',
  // آینه‌ی داده‌ی عمومی بایننس؛ از منطقه‌هایی که api.binance.com خطای
  // HTTP 451 می‌دهد هم کار می‌کند.
  'https://data-api.binance.vision/api/v3'
];

var DEFAULT_WATCHLIST = ['BTC', 'ETH', 'BNB', 'SOL'];

var DISCLAIMER =
  '⚠️ این تحلیل صرفاً آموزشی است و توصیه‌ی مالی یا سیگنال خرید/فروش نیست. ' +
  'هیچ سودی تضمین نمی‌شود؛ تصمیم و مدیریت ریسک با خودتان است.';

// برچسب‌های استراتژی (همان مقادیر strategy.py)
var BULLISH = 'صعودی';
var BEARISH = 'نزولی';
var RANGE = 'رنج';
var TOWARD_CEILING = 'به سمت سقف';
var TOWARD_FLOOR = 'به سمت کف';
var NEUTRAL = 'خنثی';
var BUY = 'خرید';
var SELL = 'فروش';
var WAIT = 'صبر کن';

// حداقل سهم رنج روزانه که باید تا هدف مانده باشد (MIN_ROOM_PCT در پایتون)
var MIN_ROOM_PCT = 15.0;

// سقف تعداد ارز در هر اسکن، برای رعایت سهمیه‌ی UrlFetch و زمان اجرا
var MAX_SCAN_COINS = 12;

var START_TEXT = [
  'سلام! 👋',
  'من ربات تحلیل بازار کریپتو هستم؛ ساختار بازار، روند و سطوح کلیدی را برایتان خلاصه می‌کنم.',
  '',
  'دستورها:',
  '/price BTC — قیمت لحظه‌ای و تغییر ۲۴ ساعته',
  '/strategy BTC — استراتژی سقف/کف روزانه با جهت ۱ ساعته و حرکت ۱۵ دقیقه',
  '/search sol — جست‌وجوی ارز در بایننس',
  '/scan — اسکن استراتژی روی واچ‌لیست شما (یا ارزهای اصلی)',
  '/add BTC و /mywatchlist — واچ‌لیست شخصی شما',
  '/alert BTC 100000 — هشدار رسیدن قیمت به عدد دلخواه',
  '/help — راهنما',
  '',
  '⚠️ این ربات ابزار آموزشی است؛ سیگنال خرید/فروش یا توصیه‌ی مالی نیست و هیچ سودی تضمین نمی‌شود.'
].join('\n');

var HELP_TEXT = [
  'راهنمای دستورها:',
  '',
  'قیمت و تحلیل:',
  '/price <نماد> — مثال: /price ETH',
  '/strategy <نماد> — استراتژی سقف/کف روزانه: کف و سقف کندل روزانه، جهت مارکت در ۱ ساعته (صعودی/رنج/نزولی) و حرکت ۱۵ دقیقه؛ تصمیم بای به سمت سقف، سل به سمت کف یا صبر، بدون ورود بر خلاف جهت مارکت. مثال: /strategy BTC',
  '/search <بخشی از اسم ارز> — جست‌وجوی ارزهای قابل معامله در بایننس، مثال: /search pepe',
  '/scan — اجرای استراتژی سقف/کف روزانه روی واچ‌لیست شخصی شما (اگر خالی باشد روی BTC, ETH, BNB, SOL) و خلاصه‌ی تصمیم بای/سل/صبر هر ارز',
  '',
  'واچ‌لیست شخصی:',
  '/add <نماد> — افزودن به واچ‌لیست شخصی، مثال: /add XRP',
  '/remove <نماد> — حذف از واچ‌لیست شخصی',
  '/mywatchlist — تصمیم استراتژی برای نمادهای شخصی شما',
  '',
  'هشدار قیمت:',
  '/alert <نماد> <قیمت> — مثال: /alert BTC 100000',
  '/alerts — هشدارهای فعال شما',
  '/delalert <شماره> — حذف هشدار، مثال: /delalert 3',
  '',
  'تحلیل‌ها صرفاً آموزشی‌اند، نه توصیه‌ی مالی.'
].join('\n');

// ---------------------------------------------------------------------------
// تنظیمات و راه‌اندازی
// ---------------------------------------------------------------------------

function getBotToken_() {
  var token = PropertiesService.getScriptProperties().getProperty('BALE_BOT_TOKEN');
  if (!token) {
    throw new Error('BALE_BOT_TOKEN در Script Properties تنظیم نشده است.');
  }
  return token;
}

/**
 * یک بار بعد از دیپلوی اجرا کنید:
 * ۱) وب‌هوک بله را روی WEBHOOK_URL تنظیم می‌کند.
 * ۲) فهرست دستورهای ربات را ثبت می‌کند.
 * ۳) تریگر یک‌دقیقه‌ای بررسی هشدارها (checkAlerts) را می‌سازد.
 * پیش‌نیاز: BALE_BOT_TOKEN و WEBHOOK_URL در Script Properties.
 * اختیاری: WEBHOOK_SECRET برای رد کردن درخواست‌های غیر بله.
 */
function setup() {
  var props = PropertiesService.getScriptProperties();
  var webhookUrl = props.getProperty('WEBHOOK_URL');
  if (!webhookUrl) {
    throw new Error('WEBHOOK_URL در Script Properties تنظیم نشده است.');
  }
  var secret = props.getProperty('WEBHOOK_SECRET');
  var url = webhookUrl + (secret
    ? (webhookUrl.indexOf('?') === -1 ? '?' : '&') + 'secret=' + encodeURIComponent(secret)
    : '');

  // drop_pending_updates صف آپدیت‌های گیرکرده (مثلاً بعد از خطای 302) را
  // پاک می‌کند تا پیام‌های قدیمی بعد از دیپلوی جدید یکجا سرازیر نشوند.
  var hookResult = baleCall_('setWebhook', {
    url: url,
    drop_pending_updates: true
  });
  Logger.log('setWebhook: ' + JSON.stringify(hookResult));

  var commandsResult = baleCall_('setMyCommands', {
    commands: [
      { command: 'start', description: 'معرفی ربات' },
      { command: 'help', description: 'راهنمای دستورها' },
      { command: 'price', description: 'قیمت لحظه‌ای، مثال: /price BTC' },
      { command: 'strategy', description: 'استراتژی سقف/کف روزانه، مثال: /strategy BTC' },
      { command: 'search', description: 'جست‌وجوی ارز، مثال: /search sol' },
      { command: 'scan', description: 'اسکن استراتژی روی واچ‌لیست' },
      { command: 'add', description: 'افزودن ارز به واچ‌لیست، مثال: /add XRP' },
      { command: 'remove', description: 'حذف ارز از واچ‌لیست' },
      { command: 'mywatchlist', description: 'تصمیم استراتژی برای واچ‌لیست شخصی' },
      { command: 'alert', description: 'هشدار قیمت، مثال: /alert BTC 100000' },
      { command: 'alerts', description: 'هشدارهای فعال شما' },
      { command: 'delalert', description: 'حذف هشدار با شماره' }
    ]
  });
  Logger.log('setMyCommands: ' + JSON.stringify(commandsResult));

  // تریگرهای قبلی checkAlerts را پاک کن تا تکراری ساخته نشود.
  ScriptApp.getProjectTriggers().forEach(function (trigger) {
    if (trigger.getHandlerFunction() === 'checkAlerts') {
      ScriptApp.deleteTrigger(trigger);
    }
  });
  ScriptApp.newTrigger('checkAlerts').timeBased().everyMinutes(1).create();
  Logger.log('تریگر یک‌دقیقه‌ای checkAlerts ساخته شد.');
}

/**
 * وب‌هوک را حذف و دوباره تنظیم می‌کند و صف پیام‌های معلق بله را خالی
 * می‌کند؛ وقتی پیام‌های قدیمی در صف گیر کرده‌اند این تابع را اجرا کنید.
 */
function resetWebhook() {
  Logger.log('deleteWebhook: ' + JSON.stringify(
    baleCall_('deleteWebhook', { drop_pending_updates: true })));
  setup();
  webhookInfo();
}

/** وضعیت وب‌هوک را در لاگ نشان می‌دهد (برای عیب‌یابی). */
function webhookInfo() {
  Logger.log(JSON.stringify(baleCall_('getWebhookInfo', {})));
}

// ---------------------------------------------------------------------------
// نقطه‌ی ورود وب‌هوک بله
// ---------------------------------------------------------------------------

/**
 * پاسخ وب‌هوک باید HTML باشد، نه متن ساده: پاسخ ContentService از مسیر
 * ریدایرکت گوگل برمی‌گردد و بله آن را «302 Found» می‌بیند، پاسخ ۲۰۰
 * نمی‌گیرد و همان آپدیت را بارها دوباره می‌فرستد (پیام تکراری و صف
 * pending_update_count). HtmlService پاسخ تمیز برمی‌گرداند.
 */
function htmlResponse_(text) {
  return HtmlService.createHtmlOutput(text);
}

function doPost(e) {
  try {
    var secret = PropertiesService.getScriptProperties().getProperty('WEBHOOK_SECRET');
    if (secret && (!e || !e.parameter || e.parameter.secret !== secret)) {
      return htmlResponse_('forbidden');
    }
    var update = JSON.parse(e.postData.contents);
    // جلوگیری از پردازش تکراری: اگر بله به هر دلیل آپدیت را دوباره
    // فرستاد (مثلاً پاسخ وب‌هوک را نگرفت)، پیام دوباره ارسال نمی‌شود.
    if (update.update_id !== undefined) {
      // چک و علامت‌گذاری زیر قفل انجام می‌شود تا دو تحویل هم‌زمانِ یک
      // آپدیت هر دو از سد dedupe رد نشوند.
      var lock = LockService.getScriptLock();
      lock.waitLock(10000);
      try {
        var cache = CacheService.getScriptCache();
        var dedupeKey = 'update_' + update.update_id;
        if (cache.get(dedupeKey)) {
          return htmlResponse_('ok');
        }
        cache.put(dedupeKey, '1', 3600);
      } finally {
        lock.releaseLock();
      }
    }
    var message = update.message || update.edited_message;
    if (message && message.chat && message.video && message.video.file_id) {
      // برای تنظیم ویدیوی خوش‌آمد: file_id ویدیویی که به ربات فرستاده
      // می‌شود برگردانده می‌شود تا مالک آن را در Script Properties بگذارد.
      sendMessage_(message.chat.id, [
        '🎬 file_id این ویدیو:',
        message.video.file_id,
        '',
        'برای نمایش این ویدیو در پیام خوش‌آمدگویی (/start)، این مقدار را در',
        'Project Settings > Script Properties با نام WELCOME_VIDEO_FILE_ID ذخیره کنید.'
      ].join('\n'));
    } else if (message && message.text && message.chat) {
      handleMessage_(message);
    }
  } catch (err) {
    Logger.log('doPost error: ' + err);
  }
  // بله فقط به پاسخ ۲۰۰ نیاز دارد؛ خطا را به بله برنمی‌گردانیم
  // تا آپدیت را دوباره نفرستد.
  return htmlResponse_('ok');
}

function doGet() {
  return htmlResponse_('Hashem Bale bot webhook is up');
}

function handleMessage_(message) {
  var chatId = message.chat.id;
  var userId = message.from ? message.from.id : chatId;
  var parts = message.text.trim().split(/\s+/);
  var command = parts[0].toLowerCase().split('@')[0]; // حذف @botname در گروه
  var args = parts.slice(1);

  try {
    switch (command) {
      case '/start':
        cmdStart_(chatId);
        break;
      case '/help':
        sendMessage_(chatId, HELP_TEXT);
        break;
      case '/price':
        cmdPrice_(chatId, args);
        break;
      case '/strategy':
        cmdStrategy_(chatId, args);
        break;
      case '/search':
        cmdSearch_(chatId, args);
        break;
      case '/scan':
        cmdScan_(chatId, userId);
        break;
      case '/add':
        cmdAdd_(chatId, userId, args);
        break;
      case '/remove':
        cmdRemove_(chatId, userId, args);
        break;
      case '/mywatchlist':
        cmdMyWatchlist_(chatId, userId);
        break;
      case '/alert':
        cmdCreateAlert_(chatId, userId, args);
        break;
      case '/alerts':
        cmdListAlerts_(chatId, userId);
        break;
      case '/delalert':
        cmdDeleteAlert_(chatId, userId, args);
        break;
      default:
        if (command.charAt(0) === '/') {
          sendMessage_(chatId, 'این دستور را نمی‌شناسم. راهنما: /help');
        }
    }
  } catch (err) {
    Logger.log('command ' + command + ' failed: ' + err);
    sendMessage_(chatId, 'خطای غیرمنتظره‌ای رخ داد؛ کمی بعد دوباره تلاش کنید.');
  }
}

// ---------------------------------------------------------------------------
// دستورها
// ---------------------------------------------------------------------------

/**
 * پیام خوش‌آمدگویی: اگر WELCOME_VIDEO_FILE_ID (ترجیحاً) یا
 * WELCOME_VIDEO_URL در Script Properties تنظیم شده باشد، ویدیوی آموزشی
 * با متن خوش‌آمد به‌عنوان کپشن فرستاده می‌شود؛ در غیر این صورت یا اگر
 * ارسال ویدیو خطا بدهد، همان متن خوش‌آمد به‌تنهایی ارسال می‌شود.
 */
function cmdStart_(chatId) {
  var props = PropertiesService.getScriptProperties();
  var video = props.getProperty('WELCOME_VIDEO_FILE_ID') ||
    props.getProperty('WELCOME_VIDEO_URL');
  if (!video) {
    sendMessage_(chatId, START_TEXT);
    return;
  }
  try {
    if (START_TEXT.length <= 1024) {
      sendVideo_(chatId, video, START_TEXT);
    } else {
      sendVideo_(chatId, video, START_TEXT.split('\n')[0]);
      sendMessage_(chatId, START_TEXT);
    }
  } catch (err) {
    Logger.log('welcome video failed, falling back to text: ' + err);
    sendMessage_(chatId, START_TEXT);
  }
}

function cmdPrice_(chatId, args) {
  if (!args.length) {
    sendMessage_(chatId, 'نماد را وارد کنید؛ مثال: /price BTC');
    return;
  }
  var ticker;
  try {
    ticker = getTicker_(args[0]);
  } catch (err) {
    sendMessage_(chatId, err.message);
    return;
  }
  var arrow = ticker.change24hPct >= 0 ? '📈' : '📉';
  sendMessage_(chatId, [
    arrow + ' ' + ticker.symbol,
    'قیمت: ' + formatNumber_(ticker.price, 4) + ' دلار',
    'تغییر ۲۴ ساعته: ' + (ticker.change24hPct >= 0 ? '+' : '') +
      ticker.change24hPct.toFixed(2) + '٪',
    'سقف ۲۴ ساعته: ' + formatNumber_(ticker.high24h, 4),
    'کف ۲۴ ساعته: ' + formatNumber_(ticker.low24h, 4)
  ].join('\n'));
}

function cmdStrategy_(chatId, args) {
  if (!args.length) {
    sendMessage_(chatId, 'نماد را وارد کنید؛ مثال: /strategy BTC');
    return;
  }
  sendMessage_(chatId, 'در حال اجرای استراتژی سقف/کف روزانه… ⏳');
  try {
    var result = fetchStrategy_(args[0]);
    var text = formatStrategy_(result.decision, result.direction, result.movement);
    try {
      var blob = buildStrategyChart_(result.decision, result.candles15);
      if (text.length <= 1024) {
        // متن کامل کپشن عکس می‌شود (سقف کپشن بله ۱۰۲۴ کاراکتر است).
        sendPhoto_(chatId, blob, text);
      } else {
        sendPhoto_(chatId, blob, text.split('\n')[0]);
        sendMessage_(chatId, text);
      }
    } catch (chartErr) {
      // اگر ساخت یا ارسال چارت خطا داد، خروجی متنی همچنان ارسال می‌شود.
      sendMessage_(chatId, text);
    }
  } catch (err) {
    sendMessage_(chatId, err.message);
  }
}

function cmdSearch_(chatId, args) {
  if (!args.length) {
    sendMessage_(chatId, 'بخشی از اسم ارز را وارد کنید؛ مثال: /search sol یا /search pepe');
    return;
  }
  var query = args[0];
  var results;
  try {
    results = searchSymbols_(query);
  } catch (err) {
    sendMessage_(chatId, err.message);
    return;
  }
  if (!results.length) {
    sendMessage_(chatId,
      'ارزی با «' + query + '» در جفت‌های USDT بایننس پیدا نشد. ' +
      'اسم کوتاه‌تری را امتحان کنید؛ مثال: /search sol');
    return;
  }
  var lines = ['🔍 نتیجه‌ی جست‌وجوی «' + query + '» (' + results.length + ' ارز):', ''];
  results.forEach(function (info) {
    lines.push('• ' + info.baseAsset + ' (' + info.symbol + ')');
  });
  lines.push('');
  lines.push('برای تحلیل با استراتژی: /strategy SOL');
  lines.push('برای قیمت: /price SOL — برای افزودن به واچ‌لیست: /add SOL');
  sendMessage_(chatId, lines.join('\n'));
}

function cmdScan_(chatId, userId) {
  var symbols = loadUser_(userId).watchlist;
  if (symbols.length) {
    scanSymbols_(chatId, symbols, '🔎 اسکن استراتژی روی واچ‌لیست شخصی شما:');
  } else {
    scanSymbols_(chatId, DEFAULT_WATCHLIST,
      '🔎 اسکن استراتژی روی ارزهای اصلی (واچ‌لیست شخصی شما خالی است؛ ' +
      'با /add ارز اضافه کنید):');
  }
}

function cmdMyWatchlist_(chatId, userId) {
  var symbols = loadUser_(userId).watchlist;
  if (!symbols.length) {
    sendMessage_(chatId,
      'واچ‌لیست شخصی شما خالی است. با دستور /add BTC اولین نماد را اضافه کنید؛ ' +
      'برای پیدا کردن ارز هم /search sol را امتحان کنید.');
    return;
  }
  scanSymbols_(chatId, symbols, '⭐ تصمیم استراتژی برای واچ‌لیست شخصی شما:');
}

function scanSymbols_(chatId, symbols, title) {
  sendMessage_(chatId, 'در حال اسکن استراتژی روی ارزها… ⏳');
  var decisions = [];
  var errors = [];
  symbols.slice(0, MAX_SCAN_COINS).forEach(function (symbol) {
    try {
      decisions.push(fetchStrategy_(symbol).decision);
    } catch (err) {
      errors.push(symbol + ': ' + err.message);
    }
  });
  if (symbols.length > MAX_SCAN_COINS) {
    errors.push('فقط ' + MAX_SCAN_COINS + ' ارز اول اسکن شدند (محدودیت سهمیه).');
  }
  sendMessage_(chatId, formatScan_(decisions, errors, title));
}

function cmdAdd_(chatId, userId, args) {
  if (!args.length) {
    sendMessage_(chatId, 'نماد را وارد کنید؛ مثال: /add BTC');
    return;
  }
  var symbol = args[0];
  var normalized;
  try {
    normalized = normalizeSymbol_(symbol);
    if (!symbolExists_(normalized)) {
      sendMessage_(chatId,
        'ارز «' + symbol + '» در جفت‌های USDT بایننس پیدا نشد. ' +
        'با دستور /search ' + symbol + ' اسم درستش را پیدا کنید.');
      return;
    }
  } catch (err) {
    sendMessage_(chatId, err.message);
    return;
  }
  var user = loadUser_(userId);
  if (user.watchlist.indexOf(normalized) !== -1) {
    sendMessage_(chatId, normalized + ' از قبل در واچ‌لیست شخصی شما هست.');
    return;
  }
  user.watchlist.push(normalized);
  saveUser_(userId, user);
  sendMessage_(chatId,
    '✅ ' + normalized + ' به واچ‌لیست شخصی شما اضافه شد.\n' +
    'از حالا در /scan و /mywatchlist بررسی می‌شود؛ ' +
    'تحلیل کاملش با /strategy ' + normalized.replace(/USDT$/, ''));
}

function cmdRemove_(chatId, userId, args) {
  if (!args.length) {
    sendMessage_(chatId, 'نماد را وارد کنید؛ مثال: /remove BTC');
    return;
  }
  var normalized = normalizeSymbol_(args[0]);
  var user = loadUser_(userId);
  var index = user.watchlist.indexOf(normalized);
  if (index === -1) {
    sendMessage_(chatId, normalized + ' در واچ‌لیست شخصی شما نیست.');
    return;
  }
  user.watchlist.splice(index, 1);
  saveUser_(userId, user);
  sendMessage_(chatId, '🗑 ' + normalized + ' از واچ‌لیست شخصی شما حذف شد.');
}

function cmdCreateAlert_(chatId, userId, args) {
  if (args.length < 2) {
    sendMessage_(chatId, 'مثال: /alert BTC 100000');
    return;
  }
  var target = parseFloat(String(args[1]).replace(/,/g, ''));
  if (!(target > 0)) {
    sendMessage_(chatId, 'قیمت هدف باید یک عدد مثبت باشد؛ مثال: /alert BTC 100000');
    return;
  }
  var ticker;
  try {
    ticker = getTicker_(args[0]);
  } catch (err) {
    sendMessage_(chatId, err.message);
    return;
  }
  var direction = target >= ticker.price ? 'above' : 'below';
  var user = loadUser_(userId);
  var alert = {
    id: nextAlertId_(),
    chatId: chatId,
    symbol: ticker.symbol,
    target: target,
    direction: direction
  };
  user.alerts.push(alert);
  saveUser_(userId, user);
  var word = direction === 'above' ? 'بالاتر از' : 'پایین‌تر از';
  sendMessage_(chatId,
    '🔔 هشدار شماره‌ی ' + alert.id + ' ثبت شد: وقتی قیمت ' + ticker.symbol +
    ' ' + word + ' ' + formatNumber_(target, 4) + ' دلار شود خبرتان می‌کنم.\n' +
    'قیمت فعلی: ' + formatNumber_(ticker.price, 4) + ' دلار');
}

function cmdListAlerts_(chatId, userId) {
  var alerts = loadUser_(userId).alerts;
  if (!alerts.length) {
    sendMessage_(chatId, 'هشدار فعالی ندارید. با دستور /alert BTC 100000 یک هشدار بسازید.');
    return;
  }
  var lines = ['🔔 هشدارهای فعال شما:'];
  alerts.forEach(function (alert) {
    var word = alert.direction === 'above' ? 'بالاتر از' : 'پایین‌تر از';
    lines.push('• شماره‌ی ' + alert.id + ': ' + alert.symbol + ' ' + word + ' ' +
      formatNumber_(alert.target, 4) + ' دلار');
  });
  lines.push('\nبرای حذف: /delalert <شماره>');
  sendMessage_(chatId, lines.join('\n'));
}

function cmdDeleteAlert_(chatId, userId, args) {
  if (!args.length || !/^\d+$/.test(args[0])) {
    sendMessage_(chatId, 'شماره‌ی هشدار را وارد کنید؛ مثال: /delalert 3');
    return;
  }
  var id = parseInt(args[0], 10);
  var user = loadUser_(userId);
  var before = user.alerts.length;
  user.alerts = user.alerts.filter(function (alert) { return alert.id !== id; });
  if (user.alerts.length === before) {
    sendMessage_(chatId, 'چنین هشداری برای شما پیدا نشد؛ فهرست را با /alerts ببینید.');
    return;
  }
  saveUser_(userId, user);
  sendMessage_(chatId, '🗑 هشدار حذف شد.');
}

// ---------------------------------------------------------------------------
// بررسی هشدارها (تریگر یک‌دقیقه‌ای)
// ---------------------------------------------------------------------------

/**
 * هر دقیقه با تریگر زمانی اجرا می‌شود: قیمت همه‌ی نمادهای هشدارها را
 * دسته‌ای می‌گیرد، هشدارهای رسیده را یک بار ارسال و حذف می‌کند.
 */
function checkAlerts() {
  var props = PropertiesService.getScriptProperties();
  var all = props.getProperties();
  var pending = []; // {userId, user, alert}
  Object.keys(all).forEach(function (key) {
    if (key.indexOf('user_') !== 0) return;
    var user;
    try {
      user = JSON.parse(all[key]);
    } catch (err) {
      return;
    }
    (user.alerts || []).forEach(function (alert) {
      pending.push({ userId: key.slice(5), user: user, alert: alert });
    });
  });
  if (!pending.length) return;

  var symbols = [];
  pending.forEach(function (item) {
    if (symbols.indexOf(item.alert.symbol) === -1) symbols.push(item.alert.symbol);
  });

  var prices;
  try {
    prices = getPrices_(symbols);
  } catch (err) {
    Logger.log('checkAlerts: could not fetch prices: ' + err);
    return;
  }

  var dirtyUsers = {};
  pending.forEach(function (item) {
    var alert = item.alert;
    var price = prices[alert.symbol];
    if (price === undefined) return;
    var triggered = alert.direction === 'above'
      ? price >= alert.target
      : price <= alert.target;
    if (!triggered) return;
    var word = alert.direction === 'above' ? 'بالاتر از' : 'پایین‌تر از';
    try {
      sendMessage_(alert.chatId,
        '🔔 هشدار قیمت ' + alert.symbol + '\n' +
        'قیمت به ' + formatNumber_(price, 4) + ' دلار رسید و ' + word +
        ' هدف شما (' + formatNumber_(alert.target, 4) + ' دلار) شد.\n\n' +
        DISCLAIMER);
    } catch (err) {
      Logger.log('could not send alert ' + alert.id + ': ' + err);
      return; // هشدار می‌ماند تا دقیقه‌ی بعد دوباره تلاش شود
    }
    item.user.alerts = item.user.alerts.filter(function (a) { return a.id !== alert.id; });
    dirtyUsers[item.userId] = item.user;
  });
  Object.keys(dirtyUsers).forEach(function (userId) {
    saveUser_(userId, dirtyUsers[userId]);
  });
}

// ---------------------------------------------------------------------------
// ذخیره‌سازی کاربر (PropertiesService)
// ---------------------------------------------------------------------------

// برای هر کاربر یک کلید user_<id> با JSON شامل واچ‌لیست و هشدارها.
// محدودیت PropertiesService: هر مقدار حداکثر ۹KB و مجموع حدود ۵۰۰KB؛
// برای واچ‌لیست و چند هشدار هر کاربر کافی است، برای هزاران کاربر نیست.

function loadUser_(userId) {
  var raw = PropertiesService.getScriptProperties().getProperty('user_' + userId);
  if (!raw) return { watchlist: [], alerts: [] };
  try {
    var user = JSON.parse(raw);
    return {
      watchlist: user.watchlist || [],
      alerts: user.alerts || []
    };
  } catch (err) {
    return { watchlist: [], alerts: [] };
  }
}

function saveUser_(userId, user) {
  PropertiesService.getScriptProperties()
    .setProperty('user_' + userId, JSON.stringify(user));
}

function nextAlertId_() {
  var lock = LockService.getScriptLock();
  lock.waitLock(10000);
  try {
    var props = PropertiesService.getScriptProperties();
    var id = parseInt(props.getProperty('NEXT_ALERT_ID') || '0', 10) + 1;
    props.setProperty('NEXT_ALERT_ID', String(id));
    return id;
  } finally {
    lock.releaseLock();
  }
}

// ---------------------------------------------------------------------------
// بله
// ---------------------------------------------------------------------------

function baleCall_(method, payload) {
  var response = UrlFetchApp.fetch(
    'https://tapi.bale.ai/bot' + getBotToken_() + '/' + method,
    {
      method: 'post',
      contentType: 'application/json',
      payload: JSON.stringify(payload),
      muteHttpExceptions: true
    }
  );
  var body = JSON.parse(response.getContentText());
  if (!body.ok) {
    throw new Error('Bale ' + method + ' failed: ' + response.getContentText());
  }
  return body.result;
}

function sendMessage_(chatId, text) {
  baleCall_('sendMessage', { chat_id: chatId, text: text });
}

function sendVideo_(chatId, video, caption) {
  // video می‌تواند file_id بله یا آدرس عمومی فایل باشد.
  return baleCall_('sendVideo', {
    chat_id: chatId,
    video: video,
    caption: caption
  });
}

function sendPhoto_(chatId, blob, caption) {
  // با وجود Blob در payload، UrlFetchApp درخواست را multipart/form-data
  // می‌فرستد؛ همان چیزی که متد sendPhoto بله می‌خواهد.
  var response = UrlFetchApp.fetch(
    'https://tapi.bale.ai/bot' + getBotToken_() + '/sendPhoto',
    {
      method: 'post',
      payload: {
        chat_id: String(chatId),
        photo: blob,
        caption: caption
      },
      muteHttpExceptions: true
    }
  );
  var body = JSON.parse(response.getContentText());
  if (!body.ok) {
    throw new Error('Bale sendPhoto failed: ' + response.getContentText());
  }
  return body.result;
}

/**
 * چارت کندلی ۱۵ دقیقه (۶۰ کندل اخیر) با خط سقف و کف روزانه روی خود چارت.
 * اول QuickChart.io امتحان می‌شود (کندل + خط چین سبز سقف + خط چین قرمز
 * کف + خط طلایی EMA20)؛ اگر در دسترس نبود، چارت داخلی Apps Script
 * ساخته می‌شود و اگر آن هم خطا داد، فراخواننده خروجی متنی می‌فرستد.
 * برچسب‌های چارت انگلیسی‌اند چون متن فارسی در رندر چارت درست
 * چیده نمی‌شود. خروجی: Blob تصویر PNG.
 */
function buildStrategyChart_(decision, candles15) {
  try {
    return buildQuickChart_(decision, candles15);
  } catch (err) {
    Logger.log('QuickChart failed, falling back to Apps Script chart: ' + err);
    return buildAppsScriptChart_(decision, candles15);
  }
}

function chartTitle_(decision) {
  return decision.symbol + ' 15m - ' + decision.action +
    (decision.reasonFa ? ' | ' + decision.reasonFa : '') +
    ' | سقف ' + fmt_(decision.ceiling) +
    ' | کف ' + fmt_(decision.floor);
}

function buildQuickChart_(decision, candles15) {
  var window = candles15.slice(-60);
  if (!window.length) throw new Error('no 15m candles for chart');
  var candleData = window.map(function (c) {
    return { x: c.openTime, o: c.open, h: c.high, l: c.low, c: c.close };
  });
  // EMA20 روی کل سری ۱۵ دقیقه حساب می‌شود و بخش متناظر با پنجره‌ی
  // نمایش روی چارت می‌آید تا ابتدای خط دقیق باشد.
  var closes = candles15.map(function (c) { return c.close; });
  var ema = emaSeries_(closes, 20);
  var emaOffset = closes.length - ema.length;
  var emaData = [];
  window.forEach(function (c, i) {
    var idx = candles15.length - window.length + i - emaOffset;
    if (idx >= 0 && idx < ema.length) emaData.push({ x: c.openTime, y: ema[idx] });
  });
  var lows = window.map(function (c) { return c.low; }).concat([decision.floor]);
  var highs = window.map(function (c) { return c.high; }).concat([decision.ceiling]);
  var min = Math.min.apply(null, lows);
  var max = Math.max.apply(null, highs);
  var span = (max - min) || 1;
  function levelLine(value, color, label, labelColor) {
    return {
      type: 'line', yMin: value, yMax: value,
      borderColor: color, borderWidth: 2, borderDash: [8, 5],
      label: {
        display: true, content: label, position: 'start',
        backgroundColor: color, color: labelColor,
        font: { size: 12, weight: 'bold' }
      }
    };
  }
  var config = {
    type: 'candlestick',
    data: {
      datasets: [
        {
          label: decision.symbol + ' 15m',
          data: candleData,
          color: { up: '#0ecb81', down: '#f6465d', unchanged: '#9aa4b2' }
        },
        {
          type: 'line', label: 'EMA20', data: emaData,
          borderColor: '#f5c542', borderWidth: 2,
          pointRadius: 0, tension: 0.2
        }
      ]
    },
    options: {
      plugins: {
        legend: { display: false },
        title: {
          display: true, text: chartTitle_(decision),
          color: '#f5c542', font: { size: 15, weight: 'bold' }
        },
        annotation: {
          annotations: (function () {
            var ann = {
              ceiling: levelLine(decision.ceiling, '#0ecb81',
                'Ceiling ' + fmt_(decision.ceiling), '#04120b'),
              floor: levelLine(decision.floor, '#f6465d',
                'Floor ' + fmt_(decision.floor), '#ffffff')
            };
            // برچسب بزرگ سیگنال روی خود تصویر، کنار آخرین کندل:
            // BUY سبز با فلش بالا، SELL قرمز با فلش پایین، WAIT خاکستری.
            var last = window[window.length - 1];
            var sig = {};
            sig[BUY] = { text: '▲ خرید', color: '#0ecb81', textColor: '#04120b' };
            sig[SELL] = { text: '▼ فروش', color: '#f6465d', textColor: '#ffffff' };
            sig[WAIT] = { text: '● صبر کن', color: '#f5c542', textColor: '#1a1405' };
            var s = sig[decision.action] || sig[WAIT];
            ann.signal = {
              type: 'label',
              xValue: last.openTime,
              yValue: last.close,
              content: ['', s.text + (decision.reasonFa ? ' | ' + decision.reasonFa : ''), fmt_(last.close)],
              backgroundColor: s.color,
              color: s.textColor,
              font: { size: 18, weight: 'bold', lineHeight: 1.4 },
              padding: { x: 14, y: 12 },
              borderRadius: 8,
              callout: {
                display: true, borderColor: s.color, borderWidth: 2,
                margin: 6
              },
              xAdjust: -115,
              yAdjust: decision.action === SELL ? 85 : -85
            };
            // خط هدف و ابطال ستاپ، جدا از خط سقف/کف روزانه.
            if (decision.target !== null && decision.target !== undefined) {
              ann.target = levelLine(decision.target, '#38bdf8',
                'Target ' + fmt_(decision.target), '#04121c');
            }
            if (decision.invalidation !== null &&
                decision.invalidation !== undefined) {
              ann.invalidation = levelLine(decision.invalidation, '#fb923c',
                'Invalidation ' + fmt_(decision.invalidation), '#1c0f04');
            }
            return ann;
          })()
        }
      },
      scales: {
        x: {
          type: 'time', time: { unit: 'hour' },
          ticks: { color: '#9aa4b2', maxTicksLimit: 8 },
          grid: { color: '#1c2330' }
        },
        y: {
          min: min - span * 0.14, max: max + span * 0.2,
          ticks: { color: '#9aa4b2' }, grid: { color: '#1c2330' }
        }
      }
    }
  };
  var response = UrlFetchApp.fetch('https://quickchart.io/chart', {
    method: 'post',
    contentType: 'application/json',
    payload: JSON.stringify({
      chart: config, width: 1000, height: 560,
      backgroundColor: '#0b0e14', format: 'png', version: '4'
    }),
    muteHttpExceptions: true
  });
  if (response.getResponseCode() !== 200) {
    throw new Error('QuickChart HTTP ' + response.getResponseCode());
  }
  return response.getBlob().setName(decision.symbol + '-15m.png');
}

/**
 * چارت جایگزین با سرویس Charts خود Apps Script. این سرویس چارت ترکیبی
 * کندل+خط ندارد، پس خط سقف/کف روی آن کشیده نمی‌شود؛ مقدار سقف/کف و
 * تصمیم در عنوان می‌آیند و بازه‌ی محور قیمت هر دو سطح را در قاب نگه
 * می‌دارد.
 */
function buildAppsScriptChart_(decision, candles15) {
  var window = candles15.slice(-60);
  if (!window.length) throw new Error('no 15m candles for chart');
  var data = Charts.newDataTable()
    .addColumn(Charts.ColumnType.STRING, 'Time')
    .addColumn(Charts.ColumnType.NUMBER, 'Low')
    .addColumn(Charts.ColumnType.NUMBER, 'Open')
    .addColumn(Charts.ColumnType.NUMBER, 'Close')
    .addColumn(Charts.ColumnType.NUMBER, 'High');
  window.forEach(function (candle) {
    data.addRow([
      Utilities.formatDate(new Date(candle.openTime), 'Asia/Tehran', 'HH:mm'),
      candle.low,
      candle.open,
      candle.close,
      candle.high
    ]);
  });
  var title = chartTitle_(decision);
  var lows = window.map(function (c) { return c.low; }).concat([decision.floor]);
  var highs = window.map(function (c) { return c.high; }).concat([decision.ceiling]);
  var min = Math.min.apply(null, lows);
  var max = Math.max.apply(null, highs);
  var span = (max - min) || 1;
  var chart = Charts.newCandlestickChart()
    .setDataTable(data)
    .setDimensions(1000, 560)
    .setTitle(title)
    .setOption('legend', { position: 'none' })
    .setOption('backgroundColor', '#0b0e14')
    .setOption('titleTextStyle', { color: '#e8e8e8', fontSize: 15 })
    .setOption('candlestick', {
      fallingColor: { stroke: '#f6465d', fill: '#f6465d' },
      risingColor: { stroke: '#0ecb81', fill: '#0ecb81' }
    })
    .setOption('hAxis', {
      textStyle: { color: '#9aa4b2', fontSize: 10 },
      showTextEvery: 10
    })
    .setOption('vAxis', {
      viewWindow: { min: min - span * 0.05, max: max + span * 0.05 },
      textStyle: { color: '#9aa4b2', fontSize: 10 },
      gridlines: { color: '#1c2330' }
    })
    .build();
  return chart.getAs('image/png').setName(decision.symbol + '-15m.png');
}

// ---------------------------------------------------------------------------
// بایننس (پورت app/market.py)
// ---------------------------------------------------------------------------

function normalizeSymbol_(raw) {
  var symbol = String(raw).trim().toUpperCase().replace(/\//g, '').replace(/-/g, '');
  if (!symbol) throw new Error('نماد خالی است.');
  if (!/USDT$/.test(symbol)) symbol += 'USDT';
  return symbol;
}

function binanceGet_(path, params) {
  var query = Object.keys(params || {}).map(function (key) {
    return encodeURIComponent(key) + '=' + encodeURIComponent(params[key]);
  }).join('&');
  var lastError = null;
  for (var i = 0; i < BINANCE_BASE_URLS.length; i++) {
    try {
      var response = UrlFetchApp.fetch(
        BINANCE_BASE_URLS[i] + path + (query ? '?' + query : ''),
        { muteHttpExceptions: true }
      );
      var code = response.getResponseCode();
      if (code === 400) throw new Error('این نماد در بایننس پیدا نشد.');
      if (code !== 200) {
        lastError = new Error('HTTP ' + code);
        continue;
      }
      return JSON.parse(response.getContentText());
    } catch (err) {
      if (err.message === 'این نماد در بایننس پیدا نشد.') throw err;
      lastError = err;
    }
  }
  throw new Error('اتصال به بایننس برقرار نشد.');
}

function getTicker_(rawSymbol) {
  var symbol = normalizeSymbol_(rawSymbol);
  var data = binanceGet_('/ticker/24hr', { symbol: symbol });
  return {
    symbol: symbol,
    price: parseFloat(data.lastPrice),
    change24hPct: parseFloat(data.priceChangePercent),
    high24h: parseFloat(data.highPrice),
    low24h: parseFloat(data.lowPrice)
  };
}

function getKlines_(rawSymbol, interval, limit) {
  var symbol = normalizeSymbol_(rawSymbol);
  var data = binanceGet_('/klines', {
    symbol: symbol,
    interval: interval,
    limit: limit || 200
  });
  var candles = data.map(function (row) {
    return {
      openTime: Number(row[0]),
      open: parseFloat(row[1]),
      high: parseFloat(row[2]),
      low: parseFloat(row[3]),
      close: parseFloat(row[4]),
      volume: parseFloat(row[5])
    };
  });
  if (candles.length < 60) {
    throw new Error('داده‌ی کافی برای تحلیل این نماد وجود ندارد.');
  }
  return candles;
}

function getPrices_(rawSymbols) {
  var seen = {};
  var symbols = [];
  rawSymbols.forEach(function (raw) {
    var symbol = normalizeSymbol_(raw);
    if (!seen[symbol]) {
      seen[symbol] = true;
      symbols.push(symbol);
    }
  });
  if (!symbols.length) return {};
  var data = binanceGet_('/ticker/price', { symbols: JSON.stringify(symbols) });
  var prices = {};
  data.forEach(function (row) {
    prices[row.symbol] = parseFloat(row.price);
  });
  return prices;
}

// --- جست‌وجوی ارز (exchangeInfo با کش یک‌ساعته در CacheService) ---

function listUsdtSymbols_() {
  var cache = CacheService.getScriptCache();
  var cached = cache.get('usdt_symbols');
  if (cached) return JSON.parse(cached);
  var payload = binanceGet_('/exchangeInfo', {});
  var symbols = [];
  (payload.symbols || []).forEach(function (entry) {
    if (entry.status === 'TRADING' && entry.quoteAsset === 'USDT' &&
        entry.isSpotTradingAllowed !== false) {
      symbols.push({ symbol: entry.symbol, baseAsset: entry.baseAsset });
    }
  });
  // مقدار کش حداکثر ۱۰۰KB است؛ فهرست جفت‌های USDT از آن کوچک‌تر است.
  cache.put('usdt_symbols', JSON.stringify(symbols), 3600);
  return symbols;
}

function cleanQuery_(query) {
  var cleaned = String(query).trim().toUpperCase()
    .replace(/\//g, '').replace(/-/g, '').replace(/ /g, '');
  if (/USDT$/.test(cleaned) && cleaned.length > 4) {
    cleaned = cleaned.slice(0, -4);
  }
  return cleaned;
}

function searchSymbols_(query, limit) {
  var cleaned = cleanQuery_(query);
  if (!cleaned) return [];
  var matches = listUsdtSymbols_().filter(function (info) {
    return info.baseAsset.toUpperCase().indexOf(cleaned) !== -1;
  });
  matches.sort(function (a, b) {
    function tier(info) {
      var base = info.baseAsset.toUpperCase();
      if (base === cleaned) return 0;
      if (base.indexOf(cleaned) === 0) return 1;
      return 2;
    }
    var diff = tier(a) - tier(b);
    if (diff !== 0) return diff;
    if (a.baseAsset.length !== b.baseAsset.length) {
      return a.baseAsset.length - b.baseAsset.length;
    }
    return a.baseAsset < b.baseAsset ? -1 : 1;
  });
  return matches.slice(0, limit || 15);
}

function symbolExists_(raw) {
  var normalized;
  try {
    normalized = normalizeSymbol_(raw);
  } catch (err) {
    return false;
  }
  return listUsdtSymbols_().some(function (info) {
    return info.symbol === normalized;
  });
}

// ---------------------------------------------------------------------------
// اندیکاتورها (پورت app/indicators.py)
// ---------------------------------------------------------------------------

function emaSeries_(values, period) {
  if (values.length < period) {
    throw new Error('need at least ' + period + ' values');
  }
  var k = 2.0 / (period + 1);
  var seed = 0;
  for (var i = 0; i < period; i++) seed += values[i];
  seed /= period;
  var out = [seed];
  for (var j = period; j < values.length; j++) {
    out.push(values[j] * k + out[out.length - 1] * (1 - k));
  }
  return out;
}

function ema_(values, period) {
  var series = emaSeries_(values, period);
  return series[series.length - 1];
}

// ---------------------------------------------------------------------------
// استراتژی سقف/کف روزانه (پورت app/strategy.py با همان آستانه‌ها)
// ---------------------------------------------------------------------------

function swingStructure_(candles, lookback) {
  var window = candles.slice(-lookback);
  var half = Math.floor(window.length / 2);
  var first = window.slice(0, half);
  var second = window.slice(half);
  function maxHigh(list) {
    return Math.max.apply(null, list.map(function (c) { return c.high; }));
  }
  function minLow(list) {
    return Math.min.apply(null, list.map(function (c) { return c.low; }));
  }
  var higher = maxHigh(second) > maxHigh(first) && minLow(second) > minLow(first);
  var lower = maxHigh(second) < maxHigh(first) && minLow(second) < minLow(first);
  if (higher) return 1;
  if (lower) return -1;
  return 0;
}

function classify1h_(candles) {
  if (candles.length < 60) throw new Error('need at least 60 hourly candles');
  var closes = candles.map(function (c) { return c.close; });
  var price = closes[closes.length - 1];
  var ema20Series = emaSeries_(closes, 20);
  var ema50 = ema_(closes, 50);
  var ema20 = ema20Series[ema20Series.length - 1];
  var gapPct = (ema20 - ema50) / ema50 * 100;
  var priceVsPct = (price - ema50) / ema50 * 100;
  var slopeBase = ema20Series[ema20Series.length - 6];
  var slopePct = (ema20Series[ema20Series.length - 1] - slopeBase) / slopeBase * 100;
  var structure = swingStructure_(candles, 24);

  var score = 0;
  var reasons = [];
  if (gapPct > 0.1) {
    score += 1;
    reasons.push('EMA20 بالای EMA50 است.');
  } else if (gapPct < -0.1) {
    score -= 1;
    reasons.push('EMA20 پایین EMA50 است.');
  } else {
    reasons.push('EMA20 و EMA50 درهم‌تنیده‌اند (نشانه‌ی رنج).');
  }

  if (priceVsPct > 0.1) {
    score += 1;
    reasons.push('قیمت بالای EMA50 یک‌ساعته است.');
  } else if (priceVsPct < -0.1) {
    score -= 1;
    reasons.push('قیمت زیر EMA50 یک‌ساعته است.');
  } else {
    reasons.push('قیمت دور EMA50 یک‌ساعته نوسان می‌کند.');
  }

  if (slopePct > 0.05) {
    score += 1;
    reasons.push('شیب EMA20 یک‌ساعته صعودی است.');
  } else if (slopePct < -0.05) {
    score -= 1;
    reasons.push('شیب EMA20 یک‌ساعته نزولی است.');
  } else {
    reasons.push('EMA20 یک‌ساعته تقریباً صاف است.');
  }

  if (structure > 0) {
    score += 1;
    reasons.push('ساختار سوئینگ ۲۴ ساعت اخیر سقف و کف بالاتر دارد.');
  } else if (structure < 0) {
    score -= 1;
    reasons.push('ساختار سوئینگ ۲۴ ساعت اخیر سقف و کف پایین‌تر دارد.');
  } else {
    reasons.push('ساختار سوئینگ جهت مشخصی ندارد.');
  }

  var direction = score >= 3 ? BULLISH : (score <= -3 ? BEARISH : RANGE);
  return { direction: direction, score: score, reasons: reasons };
}

function movement15m_(candles) {
  if (candles.length < 30) throw new Error('need at least 30 fifteen-minute candles');
  var closes = candles.map(function (c) { return c.close; });
  var price = closes[closes.length - 1];
  var ema20Series = emaSeries_(closes, 20);
  var ema20 = ema20Series[ema20Series.length - 1];
  var slopeBase = ema20Series[ema20Series.length - 5];
  var slopePct = (ema20Series[ema20Series.length - 1] - slopeBase) / slopeBase * 100;
  var netBase = closes[closes.length - 5];
  var netPct = (closes[closes.length - 1] - netBase) / netBase * 100;
  var structure = swingStructure_(candles, 8);

  var score = 0;
  var reasons = [];
  if (structure > 0) {
    score += 1;
    reasons.push('در ۱۵ دقیقه سقف و کف بالاتر ساخته می‌شود.');
  } else if (structure < 0) {
    score -= 1;
    reasons.push('در ۱۵ دقیقه سقف و کف پایین‌تر ساخته می‌شود.');
  }

  if (price > ema20) {
    score += 1;
    reasons.push('قیمت بالای EMA20 پانزده‌دقیقه‌ای است.');
  } else if (price < ema20) {
    score -= 1;
    reasons.push('قیمت زیر EMA20 پانزده‌دقیقه‌ای است.');
  }

  if (slopePct > 0.02) {
    score += 1;
    reasons.push('شیب EMA20 پانزده‌دقیقه‌ای رو به بالا است.');
  } else if (slopePct < -0.02) {
    score -= 1;
    reasons.push('شیب EMA20 پانزده‌دقیقه‌ای رو به پایین است.');
  }

  if (netPct > 0.05) {
    score += 1;
    reasons.push('حرکت خالص یک ساعت اخیر مثبت است.');
  } else if (netPct < -0.05) {
    score -= 1;
    reasons.push('حرکت خالص یک ساعت اخیر منفی است.');
  }

  var movement;
  if (score >= 3) {
    movement = TOWARD_CEILING;
  } else if (score <= -3) {
    movement = TOWARD_FLOOR;
  } else {
    movement = NEUTRAL;
    reasons.push('حرکت ۱۵ دقیقه جهت مشخصی ندارد.');
  }
  var recent = candles.slice(-8);
  return {
    movement: movement,
    score: score,
    reasons: reasons,
    swingHigh: Math.max.apply(null, recent.map(function (c) { return c.high; })),
    swingLow: Math.min.apply(null, recent.map(function (c) { return c.low; }))
  };
}

function decide_(symbol, price, floor, ceiling, direction1h, movement, swingHigh, swingLow) {
  if (ceiling <= floor) throw new Error('ceiling must be above floor');
  var rangeSize = ceiling - floor;
  var positionPct = (price - floor) / rangeSize * 100;
  var midpoint = (floor + ceiling) / 2;
  var decision = {
    symbol: symbol,
    price: price,
    floor: floor,
    ceiling: ceiling,
    positionPct: positionPct,
    direction1h: direction1h,
    movement15m: movement,
    action: WAIT,
    target: null,
    invalidation: null,
    breakout: false,
    reasons: []
  };

  // بریک‌اوت: دنبال حرکت نمی‌رویم؛ صبر برای ری‌تست سطح شکسته‌شده.
  if (price > ceiling || price < floor) {
    decision.breakout = true;
    var broken = price > ceiling ? ceiling : floor;
    var side = price > ceiling ? 'بالای سقف' : 'زیر کف';
    decision.invalidation = broken;
    decision.reasons.push(
      'قیمت ' + side + ' روزانه شکسته است؛ دنبال‌کردن حرکت پرریسک است، ' +
      'برای ورود صبر کنید تا سطح شکسته‌شده دوباره تست شود (ری‌تست).');
    return decision;
  }

  function buy() {
    if (100 - positionPct < MIN_ROOM_PCT) {
      decision.reasons.push(
        'قیمت خیلی نزدیک سقف روزانه است و فضای کافی تا هدف نمانده؛ صبر کنید.');
      return decision;
    }
    decision.action = BUY;
    decision.target = ceiling;
    if (swingLow !== null && swingLow !== undefined &&
        floor < swingLow && swingLow < price) {
      decision.invalidation = swingLow;
    } else if (midpoint < price) {
      decision.invalidation = midpoint;
    } else {
      decision.invalidation = floor;
    }
    decision.reasons.push(
      'جهت ۱ ساعته و حرکت ۱۵ دقیقه هم‌جهت‌اند؛ ستاپ بای به سمت سقف روزانه.');
    return decision;
  }

  function sell() {
    if (positionPct < MIN_ROOM_PCT) {
      decision.reasons.push(
        'قیمت خیلی نزدیک کف روزانه است و فضای کافی تا هدف نمانده؛ صبر کنید.');
      return decision;
    }
    decision.action = SELL;
    decision.target = floor;
    if (swingHigh !== null && swingHigh !== undefined &&
        price < swingHigh && swingHigh < ceiling) {
      decision.invalidation = swingHigh;
    } else if (price < midpoint) {
      decision.invalidation = midpoint;
    } else {
      decision.invalidation = ceiling;
    }
    decision.reasons.push(
      'جهت ۱ ساعته و حرکت ۱۵ دقیقه هم‌جهت‌اند؛ ستاپ سل به سمت کف روزانه.');
    return decision;
  }

  if (direction1h === BULLISH) {
    if (movement === TOWARD_CEILING) return buy();
    decision.reasons.push(
      'جهت ۱ ساعته صعودی است ولی حرکت ۱۵ دقیقه هم‌جهت نیست؛ ' +
      'این پولبک است و بر خلاف جهت مارکت سل نمی‌زنیم؛ صبر کنید.');
    return decision;
  }
  if (direction1h === BEARISH) {
    if (movement === TOWARD_FLOOR) return sell();
    decision.reasons.push(
      'جهت ۱ ساعته نزولی است ولی حرکت ۱۵ دقیقه هم‌جهت نیست؛ ' +
      'بر خلاف جهت مارکت بای نمی‌زنیم؛ صبر کنید.');
    return decision;
  }
  // رنج: حرکت ۱۵ دقیقه به سمت هر مرزی که می‌رود همان سمت معامله می‌شود.
  if (movement === TOWARD_CEILING) return buy();
  if (movement === TOWARD_FLOOR) return sell();
  decision.reasons.push(
    'بازار ۱ ساعته رنج است و حرکت ۱۵ دقیقه جهت مشخصی ندارد؛ صبر کنید.');
  return decision;
}


// ---------------------------------------------------------------------------
// استراتژی SMC/ICT (نسخه‌ی جدا؛ بک‌تست LuxAlgo روی BTC 15m)
// BOS/CHoCH + جاروب نقدینگی + ری‌تست FVG/اوردربلاک، فقط هم‌جهت با جهت
// ۱ ساعته (EMA20/EMA50 روی کندل‌های بسته)، هماهنگ با سقف/کف روزانه.
// هدف ۱٫۲R و حد ضرر ساختاری، مثل نسخه‌ی Pine بک‌تست‌شده.
// هشدار صادقانه: در بک‌تست، خارج از نمونه منفی بود؛ این نسخه برای
// مشاهده/پیپر است، نه معامله‌ی واقعی.
// ---------------------------------------------------------------------------

function atr_(candles, period) {
  var trs = [];
  for (var i = 1; i < candles.length; i++) {
    var c = candles[i], p = candles[i - 1];
    trs.push(Math.max(c.high - c.low,
      Math.abs(c.high - p.close), Math.abs(c.low - p.close)));
  }
  var tail = trs.slice(-period);
  var sum = 0;
  tail.forEach(function (v) { sum += v; });
  return tail.length ? sum / tail.length : 0;
}

function lastPivot_(candles, len, isHigh) {
  for (var i = candles.length - 1 - len; i >= len; i--) {
    var ok = true;
    for (var j = i - len; j <= i + len; j++) {
      if (j === i) continue;
      if (isHigh && candles[j].high >= candles[i].high) { ok = false; break; }
      if (!isHigh && candles[j].low <= candles[i].low) { ok = false; break; }
    }
    if (ok) return { price: isHigh ? candles[i].high : candles[i].low, index: i };
  }
  return null;
}

function smcSignal_(candles15All, hourlyAll, floor, ceiling) {
  // فقط کندل‌های بسته: آخرین کندل در حال شکل‌گیری کنار گذاشته می‌شود.
  var candles = candles15All.slice(0, -1);
  var hourly = hourlyAll.slice(0, -1);
  var last = candles[candles.length - 1];
  var prev = candles[candles.length - 2];
  var hCloses = hourly.map(function (c) { return c.close; });
  var hBull = ema_(hCloses, 20) > ema_(hCloses, 50);
  var hBear = ema_(hCloses, 20) < ema_(hCloses, 50);
  var atr = atr_(candles, 14);
  var body = Math.abs(last.close - last.open);
  var dispUp = last.close > last.open && atr > 0 && body >= 0.45 * atr;
  var dispDn = last.close < last.open && atr > 0 && body >= 0.45 * atr;
  var swingHigh = lastPivot_(candles, 3, true);
  var swingLow = lastPivot_(candles, 3, false);
  var bosUp = swingHigh && last.close > swingHigh.price && prev.close <= swingHigh.price;
  var bosDn = swingLow && last.close < swingLow.price && prev.close >= swingLow.price;
  var sweepLow = swingLow && last.low < swingLow.price &&
    last.close > swingLow.price && last.close > last.open;
  var sweepHigh = swingHigh && last.high > swingHigh.price &&
    last.close < swingHigh.price && last.close < last.open;
  // آخرین FVG در ۲۴ کندل اخیر و ری‌تست آن با کندل بسته‌ی آخر
  var bullFvgRetest = false, bearFvgRetest = false;
  for (var i = candles.length - 3; i >= Math.max(2, candles.length - 25); i--) {
    if (!bullFvgRetest && candles[i].low > candles[i - 2].high) {
      var top = candles[i].low;
      bullFvgRetest = last.low <= top && last.close > top && last.close > last.open;
      if (bullFvgRetest) break;
    }
    if (!bearFvgRetest && candles[i].high < candles[i - 2].low) {
      var bot = candles[i].high;
      bearFvgRetest = last.high >= bot && last.close < bot && last.close < last.open;
      if (bearFvgRetest) break;
    }
  }
  var range = ceiling - floor;
  var posPct = range > 0 ? (last.close - floor) / range * 100 : 50;
  var out = {
    action: WAIT, reasonFa: 'ستاپ SMC کامل نیست', target: null,
    invalidation: null, price: last.close, positionPct: posPct,
    direction1h: hBull ? BULLISH : (hBear ? BEARISH : RANGE),
    breakout: last.close > ceiling || last.close < floor
  };
  var recentLow = Math.min(last.low, prev.low, candles[candles.length - 3].low);
  var recentHigh = Math.max(last.high, prev.high, candles[candles.length - 3].high);
  if (hBull && dispUp && (bosUp || sweepLow || bullFvgRetest)) {
    if (!(last.close >= ceiling || posPct <= 85)) {
      out.reasonFa = 'نزدیک سقف روزانه؛ فضای کافی نیست';
      return out;
    }
    var stopL = (sweepLow ? last.low : Math.min(swingLow ? swingLow.price : recentLow, recentLow)) - 0.2 * atr;
    var riskL = last.close - stopL;
    if (riskL > 0 && riskL <= 3 * atr &&
        (last.close >= ceiling || (ceiling - last.close) >= riskL * 0.7)) {
      out.action = BUY;
      out.invalidation = stopL;
      out.target = last.close + riskL * 1.2;
      out.reasonFa = sweepLow ? 'جاروب نقدینگی + برگشت' :
        (bosUp ? 'شکست ساختار + FVG' : 'ری‌تست FVG/اوردربلاک');
      return out;
    }
    out.reasonFa = 'ریسک ستاپ خرید مناسب نیست';
    return out;
  }
  if (hBear && dispDn && (bosDn || sweepHigh || bearFvgRetest)) {
    if (!(last.close <= floor || posPct >= 15)) {
      out.reasonFa = 'نزدیک کف روزانه؛ فضای کافی نیست';
      return out;
    }
    var stopS = (sweepHigh ? last.high : Math.max(swingHigh ? swingHigh.price : recentHigh, recentHigh)) + 0.2 * atr;
    var riskS = stopS - last.close;
    if (riskS > 0 && riskS <= 3 * atr &&
        (last.close <= floor || (last.close - floor) >= riskS * 0.7)) {
      out.action = SELL;
      out.invalidation = stopS;
      out.target = last.close - riskS * 1.2;
      out.reasonFa = sweepHigh ? 'جاروب نقدینگی + برگشت' :
        (bosDn ? 'شکست ساختار + FVG' : 'ری‌تست FVG/اوردربلاک');
      return out;
    }
    out.reasonFa = 'ریسک ستاپ فروش مناسب نیست';
    return out;
  }
  if ((bosUp || sweepLow || bullFvgRetest) && !hBull) {
    out.reasonFa = 'خلاف جهت ۱ ساعته؛ ورود ممنوع';
  } else if ((bosDn || sweepHigh || bearFvgRetest) && !hBear) {
    out.reasonFa = 'خلاف جهت ۱ ساعته؛ ورود ممنوع';
  }
  return out;
}

function fetchStrategy_(rawSymbol) {
  var symbol = normalizeSymbol_(rawSymbol);
  var daily = getKlines_(symbol, '1d', 90);
  var hourly = getKlines_(symbol, '1h', 200);
  var fifteen = getKlines_(symbol, '15m', 200);
  if (daily.length < 2) throw new Error('need at least 2 daily candles');
  var previousDay = daily[daily.length - 2]; // آخرین کندل روزانه‌ی تکمیل‌شده
  var direction = classify1h_(hourly);
  var movement = movement15m_(fifteen);
  var smc = smcSignal_(fifteen, hourly, previousDay.low, previousDay.high);
  var decision = {
    symbol: symbol,
    price: smc.price,
    floor: previousDay.low,
    ceiling: previousDay.high,
    positionPct: smc.positionPct,
    direction1h: smc.direction1h,
    movement15m: movement.movement,
    action: smc.action,
    target: smc.target,
    invalidation: smc.invalidation,
    breakout: smc.breakout,
    reasonFa: smc.reasonFa,
    reasons: [smc.reasonFa + '؛ جهت ۱ ساعته: ' + smc.direction1h +
      '؛ فقط هم‌جهت با ۱ ساعته و هماهنگ با سقف/کف روزانه.']
  };
  return {
    decision: decision,
    direction: direction,
    movement: movement,
    candles15: fifteen
  };
}

// ---------------------------------------------------------------------------
// قالب‌بندی خروجی (همان قالب format_strategy / format_scan در پایتون)
// ---------------------------------------------------------------------------

function fmt_(value) {
  // معادل signals._fmt
  if (value >= 1000) return formatNumber_(value, 0);
  if (value >= 1) return formatNumber_(value, 2);
  return value.toFixed(6);
}

function formatNumber_(value, decimals) {
  var parts = Number(value).toFixed(decimals).split('.');
  parts[0] = parts[0].replace(/\B(?=(\d{3})+(?!\d))/g, ',');
  return parts.join('.');
}

function rangeBar_(positionPct) {
  var cells = 10;
  var filled = Math.max(0, Math.min(cells, Math.round(positionPct / 100 * cells)));
  var bar = '';
  for (var i = 0; i < cells; i++) bar += i < filled ? '▓' : '░';
  return bar;
}

function positionLabel_(decision) {
  if (decision.breakout) return 'بیرون رنج روزانه';
  if (decision.positionPct < 33) return 'نزدیک کف';
  if (decision.positionPct > 66) return 'نزدیک سقف';
  return 'میانه‌ی رنج';
}

function summary_(decision) {
  if (decision.reasonFa) {
    return decision.action + ' — ' + decision.reasonFa +
      ' (SMC/ICT، هم‌جهت با جهت ۱ ساعته).';
  }
  if (decision.breakout) {
    var side = decision.price > decision.ceiling ? 'سقف' : 'کف';
    return 'قیمت ' + side + ' روزانه را شکسته است؛ دنبالش نمی‌کنیم و ' +
      'برای ری‌تست سطح شکسته‌شده صبر می‌کنیم.';
  }
  if (decision.action === BUY) {
    if (decision.direction1h === BULLISH) {
      return 'جهت ۱ ساعته صعودی است و حرکت ۱۵ دقیقه هم به سمت سقف است؛ ' +
        'ستاپ بای هم‌جهت با مارکت.';
    }
    return 'مارکت ۱ ساعته رنج است و حرکت ۱۵ دقیقه به سمت سقف می‌رود؛ ' +
      'ستاپ بای تا سقف روزانه.';
  }
  if (decision.action === SELL) {
    if (decision.direction1h === BEARISH) {
      return 'جهت ۱ ساعته نزولی است و حرکت ۱۵ دقیقه هم به سمت کف است؛ ' +
        'ستاپ سل هم‌جهت با مارکت.';
    }
    return 'مارکت ۱ ساعته رنج است و حرکت ۱۵ دقیقه به سمت کف می‌رود؛ ' +
      'ستاپ سل تا کف روزانه.';
  }
  if (decision.reasons.length) return decision.reasons[0];
  return 'شرایط ورود فراهم نیست؛ صبر می‌کنیم.';
}

function formatStrategy_(decision, direction, movement) {
  var icons = {};
  icons[BUY] = '🟢';
  icons[SELL] = '🔴';
  icons[WAIT] = '🟡';
  var lines = [
    icons[decision.action] + ' ' + decision.symbol + ' — ' + decision.action,
    summary_(decision),
    '',
    'قیمت فعلی: ' + fmt_(decision.price) + ' دلار',
    'سقف روزانه: ' + fmt_(decision.ceiling) + ' دلار',
    'کف روزانه: ' + fmt_(decision.floor) + ' دلار',
    'موقعیت در رنج: ' + rangeBar_(decision.positionPct) + ' ' +
      Math.round(decision.positionPct) + '٪ (' + positionLabel_(decision) + ')'
  ];
  if ((decision.action === BUY || decision.action === SELL) &&
      decision.target !== null) {
    lines.push('هدف: ' + fmt_(decision.target) + ' دلار');
    if (decision.invalidation !== null) {
      lines.push('ابطال ستاپ: ' + fmt_(decision.invalidation) + ' دلار');
    }
  } else if (decision.breakout && decision.invalidation !== null) {
    lines.push('سطح ری‌تست: ' + fmt_(decision.invalidation) + ' دلار');
  }
  lines.push('');
  lines.push('روزانه: رنج بین ' + fmt_(decision.floor) + ' و ' +
    fmt_(decision.ceiling) + ' دلار');
  lines.push('۱ ساعته: ' + decision.direction1h + ' (امتیاز ' +
    (direction.score >= 0 ? '+' : '') + direction.score + ' از ۴)');
  lines.push('۱۵ دقیقه: ' + decision.movement15m + ' (امتیاز ' +
    (movement.score >= 0 ? '+' : '') + movement.score + ' از ۴)');
  lines.push('');
  lines.push('چرا؟');
  var reasons = [];
  direction.reasons.slice(0, 2).concat(movement.reasons.slice(0, 2))
    .forEach(function (reason) {
      if (reasons.indexOf(reason) === -1) reasons.push(reason);
    });
  reasons.slice(0, 4).forEach(function (reason) {
    lines.push('• ' + reason);
  });
  lines.push('');
  lines.push('ریسک: حد ضرر و حجم را از قبل مشخص کنید و خلاف جهت مارکت وارد نشوید.');
  lines.push(DISCLAIMER);
  return lines.join('\n');
}

function formatScan_(decisions, errors, title) {
  var order = {};
  order[BUY] = 0;
  order[SELL] = 1;
  order[WAIT] = 2;
  var icons = {};
  icons[BUY] = '🟢';
  icons[SELL] = '🔴';
  icons[WAIT] = '🟡';
  var lines = [title || '🔎 اسکن استراتژی سقف/کف روزانه:', ''];
  decisions.slice().sort(function (a, b) {
    if (order[a.action] !== order[b.action]) return order[a.action] - order[b.action];
    return a.symbol < b.symbol ? -1 : 1;
  }).forEach(function (decision) {
    var base = decision.symbol.replace(/USDT$/, '');
    var line = icons[decision.action] + ' ' + base + ' — ' + decision.action +
      ' | قیمت ' + fmt_(decision.price) + ' دلار' +
      ' | موقعیت در رنج ' + Math.round(decision.positionPct) + '٪';
    if ((decision.action === BUY || decision.action === SELL) &&
        decision.target !== null) {
      line += ' | هدف ' + fmt_(decision.target) + ' دلار';
    }
    lines.push(line);
  });
  (errors || []).forEach(function (error) {
    lines.push('⚪ ' + error);
  });
  lines.push('');
  lines.push('برای تحلیل کامل هر ارز: /strategy BTC');
  lines.push(DISCLAIMER);
  return lines.join('\n');
}
