/*
 * hijack.js —— 接管 App 指令通道的 frida 一体脚本
 *
 * 五段互相独立，每段自己 try/catch，一段失败不影响其余。
 * 用不到的段直接在前面加 // 注掉，或用 ENABLE 开关关掉。
 *
 * 用法：
 *   frida -U -f <包名> -l hijack.js --no-pause
 *   frida -U -n <进程名> -l hijack.js
 *
 * 改下面 CONFIG 里的常量即可换目标，别改脚本主体。
 */

// ============================================================ CONFIG

var CONFIG = {
    // 真实服务端 → 本地假服务端
    REAL_HOST:  'api.target.com',
    REAL_BASE:  'https://api.target.com',
    LOCAL_BASE: 'http://127.0.0.1:18080',

    // 指令相关的类名（用 B3 的 enumerateLoadedClasses 先找出来再填）
    HANDLER_CLASS: 'com.target.net.CommandHandler',   // 命令分发类
    COMMAND_CLASS: 'com.target.net.Command',          // 指令实体类
    HANDLER_METHOD: 'handle',                          // 分发方法名
    CMD_FIELD: 'cmd',                                  // opcode 字段名
    PAYLOAD_FIELD: 'payload',

    VERIFY_CLASS: 'com.target.net.SigVerify',          // 签名校验类（没有就留空）
    VERIFY_METHOD: 'verify',

    // 打开/关闭各段
    ENABLE_UNPIN:      true,
    ENABLE_REDIRECT:   true,
    ENABLE_LOG_BODY:   true,
    ENABLE_HANDLER:    true,   // 打点（只观察）
    ENABLE_VERIFY_OFF: false,  // 关掉签名校验（确认需要时再开）
    ENABLE_INJECT:     false,  // 启动时直调一条指令（填下面的样例）
    INJECT_OPCODE:     0x10,
    INJECT_PAYLOAD:    '{"x":1}',
};

function log(tag, msg) {
    console.log('[' + tag + '] ' + msg);
}

// ============================================================ 1. 证书固定全放行

if (CONFIG.ENABLE_UNPIN) {
    // 1a. Java 层 TrustManager
    try {
        Java.perform(function () {
            var X509TrustManager = Java.use('javax.net.ssl.X509TrustManager');
            var SSLContext = Java.use('javax.net.ssl.SSLContext');

            var TM = Java.registerClass({
                name: 'com.hijack.TrustAll',
                implements: [X509TrustManager],
                methods: {
                    checkClientTrusted: function () {},
                    checkServerTrusted: function () {},
                    getAcceptedIssuers: function () { return []; }
                }
            });

            var ctx = SSLContext.getInstance('TLS');
            ctx.init(null, [TM.$new()], null);

            SSLContext.getInstance.overload('java.lang.String').implementation = function (p) {
                return ctx;
            };
            log('unpin', 'X509TrustManager 全放行');
        });
    } catch (e) { log('unpin', 'TrustManager 段失败: ' + e); }

    // 1b. OkHttp CertificatePinner
    try {
        Java.perform(function () {
            var P = Java.use('okhttp3.CertificatePinner');
            P.check.overload('java.lang.String', 'java.util.List').implementation = function () {};
            try {
                P.check.overload('java.lang.String', '[Ljava.security.cert.Certificate;')
                 .implementation = function () {};
            } catch (e2) {}
            log('unpin', 'CertificatePinner 空实现');
        });
    } catch (e) { log('unpin', 'CertificatePinner 段未命中（OkHttp 版本不同或未使用）'); }

    // 1c. HostnameVerifier
    try {
        Java.perform(function () {
            var H = Java.use('javax.net.ssl.HttpsURLConnection');
            var V = Java.registerClass({
                name: 'com.hijack.AnyHost',
                implements: [Java.use('javax.net.ssl.HostnameVerifier')],
                methods: { verify: function () { return true; } }
            });
            H.setDefaultHostnameVerifier(V.$new());
            log('unpin', 'HostnameVerifier 全放行');
        });
    } catch (e) { log('unpin', 'HostnameVerifier 段失败: ' + e); }

    // 1d. 原生层（BoringSSL / OpenSSL）
    try {
        ['SSL_get_verify_result', 'SSL_CTX_set_verify'].forEach(function (name) {
            var f = Module.findExportByName(null, name);
            if (!f) return;
            if (name === 'SSL_get_verify_result') {
                Interceptor.replace(f, new NativeCallback(function () {
                    return 0;   // X509_V_OK
                }, 'long', ['pointer']));
            } else {
                Interceptor.attach(f, {
                    onEnter: function () {
                        this.mode = 0;   // SSL_VERIFY_NONE
                    }
                });
            }
            log('unpin', '原生 ' + name + ' 已 hook');
        });
    } catch (e) { log('unpin', '原生段失败: ' + e); }
}

// ============================================================ 2. 请求重定向

if (CONFIG.ENABLE_REDIRECT) {
    // 2a. java.net.URL —— 覆盖 HttpsURLConnection 和一部分自封装库
    try {
        Java.perform(function () {
            var U = Java.use('java.net.URL');
            U.$init.overload('java.lang.String').implementation = function (u) {
                if (u && u.indexOf(CONFIG.REAL_HOST) >= 0) {
                    var nu = u.split(CONFIG.REAL_BASE).join(CONFIG.LOCAL_BASE);
                    log('redirect', nu);
                    return this.$init(nu);
                }
                return this.$init(u);
            };
            log('redirect', 'java.net.URL 已接管');
        });
    } catch (e) { log('redirect', 'URL 段失败: ' + e); }

    // 2b. OkHttp HttpUrl —— OkHttp 不走 java.net.URL
    try {
        Java.perform(function () {
            var HttpUrl = Java.use('okhttp3.HttpUrl');
            var Parser = Java.use('okhttp3.HttpUrl$Parser');
            Parser.parse.implementation = function (url) {
                if (url && url.indexOf(CONFIG.REAL_HOST) >= 0) {
                    var nu = url.split(CONFIG.REAL_BASE).join(CONFIG.LOCAL_BASE);
                    log('redirect', nu);
                    return this.parse(nu);
                }
                return this.parse(url);
            };
            log('redirect', 'okhttp3.HttpUrl$Parser 已接管');
        });
    } catch (e) { log('redirect', 'HttpUrl 段未命中'); }

    // 2c. Retrofit baseUrl
    try {
        Java.perform(function () {
            var R = Java.use('retrofit2.Retrofit$Builder');
            R.baseUrl.overload('java.lang.String').implementation = function (u) {
                if (u && u.indexOf(CONFIG.REAL_HOST) >= 0) {
                    var nu = u.split(CONFIG.REAL_BASE).join(CONFIG.LOCAL_BASE);
                    log('redirect', 'baseUrl ' + nu);
                    return this.baseUrl(nu);
                }
                return this.baseUrl(u);
            };
        });
    } catch (e) { /* 没用 Retrofit，正常 */ }
}

// ============================================================ 3. 打印/替换响应体

var PATCHER = {};   // 需要替换某个接口时，往这里塞 url 关键字 → 返回体

if (CONFIG.ENABLE_LOG_BODY) {
    try {
        Java.perform(function () {
            var ResponseBody = Java.use('okhttp3.ResponseBody');
            var Builder = Java.use('okhttp3.Response$Builder');

            // 4.x 是 create(MediaType, String)，3.x 是 create(MediaType, String) 也对
            var createStr = null;
            try {
                createStr = ResponseBody.create.overload('okhttp3.MediaType', 'java.lang.String');
            } catch (e) {
                try {
                    createStr = ResponseBody.create.overload('okhttp3.MediaType', '[B');
                } catch (e2) {}
            }

            Builder.body.implementation = function (body) {
                try {
                    var s = body.string();          // 只能读一次，读完必须重建
                    log('resp', s.substring(0, 400));

                    var replaced = s;
                    Object.keys(PATCHER).forEach(function (k) {
                        if (s.indexOf(k) >= 0) {
                            replaced = PATCHER[k];
                            log('resp', '已替换 (' + k + ')');
                        }
                    });

                    if (createStr) {
                        return this.body(createStr.call(ResponseBody,
                            body.contentType(), replaced));
                    }
                    return this.body(body);
                } catch (e) {
                    log('resp', '读体失败: ' + e);
                    return this.body(body);
                }
            };
            log('resp', 'OkHttp 响应体已挂钩');
        });
    } catch (e) { log('resp', 'OkHttp 段未命中（可能不是 OkHttp）'); }
}

// ============================================================ 4. 分发函数打点 + 直调

if (CONFIG.ENABLE_HANDLER && CONFIG.HANDLER_CLASS) {
    try {
        Java.perform(function () {
            var H = Java.use(CONFIG.HANDLER_CLASS);

            // 4a. 打点：真实下发的每一条指令都打出来，跑一天就有完整 opcode 表
            var names = H.class.getDeclaredMethods();
            var hit = 0;
            for (var i = 0; i < names.length; i++) {
                var m = names[i];
                if (m.getName() !== CONFIG.HANDLER_METHOD) continue;
                var argc = m.getParameterTypes().length;
                var ov = H[CONFIG.HANDLER_METHOD].overloads.filter(function (o) {
                    return o.argumentTypes.length === argc;
                })[0];
                if (!ov) continue;
                ov.implementation = function () {
                    try {
                        var a0 = arguments[0];
                        var op = a0[CONFIG.CMD_FIELD].value;
                        var pl = '';
                        try { pl = a0[CONFIG.PAYLOAD_FIELD].value; } catch (e) {}
                        log('cmd', 'op=' + op + ' payload=' + String(pl).substring(0, 200));
                    } catch (e) {
                        log('cmd', '打点取值失败: ' + e);
                    }
                    return ov.apply(this, arguments);
                };
                hit++;
            }
            log('cmd', '分发方法已打点 x' + hit);
        });
    } catch (e) { log('cmd', '分发段未命中: ' + e); }

    // 4b. 直调：绕过网络、认证、签名、序号，直接让客户端执行
    if (CONFIG.ENABLE_INJECT) {
        setTimeout(function () {
            try {
                Java.perform(function () {
                    var C = Java.use(CONFIG.COMMAND_CLASS);
                    var H = Java.use(CONFIG.HANDLER_CLASS);

                    var c = C.$new();
                    c[CONFIG.CMD_FIELD].value = CONFIG.INJECT_OPCODE;
                    try { c[CONFIG.PAYLOAD_FIELD].value = CONFIG.INJECT_PAYLOAD; } catch (e) {}

                    var target = H[CONFIG.HANDLER_METHOD].overloads.filter(function (o) {
                        return o.argumentTypes.length === 1
                            && o.argumentTypes[0].className === C.class.getName();
                    })[0];

                    if (!target) {
                        log('inject', '找不到单参 handle 重载，检查 HANDLER_CLASS / COMMAND_CLASS');
                        return;
                    }
                    log('inject', '直调 op=' + CONFIG.INJECT_OPCODE);
                    target.call(H.$new(), c);   // 若 handle 是 static，改成 target.call(null, c)
                });
            } catch (e) { log('inject', '直调失败: ' + e); }
        }, 3000);   // 等 App 初始化完
    }
}

// ============================================================ 5. 签名校验绕过

if (CONFIG.ENABLE_VERIFY_OFF && CONFIG.VERIFY_CLASS) {
    try {
        Java.perform(function () {
            var V = Java.use(CONFIG.VERIFY_CLASS);
            var ms = V.class.getDeclaredMethods();
            var n = 0;
            for (var i = 0; i < ms.length; i++) {
                if (ms[i].getName() !== CONFIG.VERIFY_METHOD) continue;
                var argc = ms[i].getParameterTypes().length;
                var ov = V[CONFIG.VERIFY_METHOD].overloads.filter(function (o) {
                    return o.argumentTypes.length === argc;
                })[0];
                if (!ov) continue;
                ov.implementation = function () {
                    log('verify', '已放行');
                    return true;      // 返回类型是 boolean 才成立；是 int 就 return 0
                };
                n++;
            }
            log('verify', '校验方法已绕过 x' + n);
        });
    } catch (e) { log('verify', '绕过失败（是否 static / 返回类型不同）: ' + e); }
}

// ============================================================ 收尾提示

setTimeout(function () {
    log('ready', '构造劫持完成。B3 打点看 opcode 表，B2 直调验证行为。');
}, 2000);
