var API = "http://127.0.0.1:8000";
var charts = {};

function showStatus(msg, type) {
    var bar = document.getElementById("statusBar");
    bar.textContent = msg;
    bar.className = "status-bar " + type;
    bar.classList.remove("hidden");
    if (type === "success" || type === "error") {
        setTimeout(function () {
            bar.classList.add("hidden");
        }, 4000);
    }
}

function fmtPrice(n) {
    if (!n && n !== 0) return "--";
    if (n >= 1e9) return "$" + (n / 1e9).toFixed(2) + "B";
    if (n >= 1e6) return "$" + (n / 1e6).toFixed(2) + "M";
    if (n >= 1e3) return "$" + (n / 1e3).toFixed(2) + "K";
    return "$" + parseFloat(n).toFixed(4);
}

function fmtVol(n) {
    if (!n && n !== 0) return "--";
    if (n >= 1e9) return (n / 1e9).toFixed(2) + "B";
    if (n >= 1e6) return (n / 1e6).toFixed(2) + "M";
    if (n >= 1e3) return (n / 1e3).toFixed(2) + "K";
    return parseFloat(n).toFixed(0);
}

function colorClass(val) {
    if (val > 0) return "positive";
    if (val < 0) return "negative";
    return "neutral";
}

function arrow(val) {
    if (val > 0) return "▲ ";
    if (val < 0) return "▼ ";
    return "";
}

function fmtTime(iso) {
    try { return new Date(iso).toLocaleString(); }
    catch (e) { return iso; }
}

function fmtTimeShort(iso) {
    try { return new Date(iso).toLocaleTimeString(); }
    catch (e) { return iso; }
}

async function loadMarkets() {
    showStatus("Fetching market data...", "loading");
    var grid = document.getElementById("marketGrid");
    grid.innerHTML = "<div class='loading'>Loading...</div>";

    try {
        var res = await fetch(API + "/markets");
        if (!res.ok) throw new Error(await res.text());
        var coins = await res.json();

        var signals = {};
        try {
            var sr = await fetch(API + "/strategy/results");
            if (sr.ok) {
                var sd = await sr.json();
                for (var i = 0; i < sd.length; i++) {
                    signals[sd[i].symbol] = sd[i].signal;
                }
            }
        } catch (e) {}

        grid.innerHTML = "";
        for (var j = 0; j < coins.length; j++) {
            grid.appendChild(buildCard(coins[j], signals[coins[j].symbol] || null));
        }

        if (coins.length > 0) {
            document.getElementById("lastUpdated").textContent =
                "Last updated: " + fmtTime(coins[0].timestamp);
        }

        showStatus("Loaded " + coins.length + " coins", "success");
    } catch (err) {
        grid.innerHTML = "<div class='loading'>Failed to load. Make sure backend is running on port 8000.</div>";
        showStatus("Error: " + err.message, "error");
    }
}

function buildCard(coin, signal) {
    var card = document.createElement("div");
    card.className = "coin-card";
    card.id = "card-" + coin.symbol;

    var chgClass = colorClass(coin.price_change_24h);
    var chgArrow = arrow(coin.price_change_24h);
    var chgAbs = Math.abs(coin.price_change_24h).toFixed(2);

    var signalHtml = "";
    if (signal) {
        signalHtml = "<div class='signal-badge signal-" + signal + "'>" + signal + "</div>";
    }

    card.innerHTML =
        "<div class='card-header'>" +
            "<img class='coin-logo'" +
                " src='https://cdn.jsdelivr.net/gh/spothq/cryptocurrency-icons/128/color/" +
                coin.symbol.toLowerCase() + ".png'" +
                " onerror=\"this.style.display='none';this.nextElementSibling.style.display='flex';\"" +
                " alt='" + coin.symbol + "' />" +
            "<div class='coin-logo-fallback'>" + coin.symbol[0] + "</div>" +
            "<div class='coin-info'>" +
                "<div class='coin-name'>" + coin.name + "</div>" +
                "<div class='coin-symbol'>" + coin.symbol + "</div>" +
            "</div>" +
            "<div class='coin-rank'>#" + coin.rank + "</div>" +
        "</div>" +
        signalHtml +
        "<div class='card-stats'>" +
            "<div class='stat-box'>" +
                "<div class='stat-label'>Price</div>" +
                "<div class='stat-value'>" + fmtPrice(coin.price) + "</div>" +
            "</div>" +
            "<div class='stat-box'>" +
                "<div class='stat-label'>24h Change</div>" +
                "<div class='stat-value " + chgClass + "'>" + chgArrow + chgAbs + "%</div>" +
            "</div>" +
            "<div class='stat-box'>" +
                "<div class='stat-label'>Volume</div>" +
                "<div class='stat-value'>" + fmtVol(coin.volume) + "</div>" +
            "</div>" +
            "<div class='stat-box'>" +
                "<div class='stat-label'>Market Cap</div>" +
                "<div class='stat-value'>" + fmtPrice(coin.market_cap) + "</div>" +
            "</div>" +
        "</div>" +
        "<div class='card-timestamp'>Updated: " + fmtTime(coin.timestamp) + "</div>" +
        "<div class='chart-label'>Price Trend</div>" +
        "<div class='chart-wrap'><canvas id='pc-" + coin.symbol + "'></canvas></div>" +
        "<div class='chart-label'>Volume</div>" +
        "<div class='chart-wrap'><canvas id='vc-" + coin.symbol + "'></canvas></div>";

    setTimeout(function () {
        drawPriceChart(coin);
        drawVolumeChart(coin);
    }, 0);

    return card;
}

async function drawPriceChart(coin) {
    var id = "pc-" + coin.symbol;
    var canvas = document.getElementById(id);
    if (!canvas) return;
    if (charts[id]) { charts[id].destroy(); delete charts[id]; }

    var labels = [];
    var prices = [];

    try {
        var res = await fetch(API + "/history?symbol=" + coin.symbol + "&limit=20");
        if (res.ok) {
            var hist = await res.json();
            if (hist.length > 1) {
                for (var i = 0; i < hist.length; i++) {
                    labels.push(fmtTimeShort(hist[i].timestamp));
                    prices.push(hist[i].price);
                }
            }
        }
    } catch (e) {}

    if (prices.length <= 1) {
        var base = coin.price;
        var pct = coin.price_change_24h / 100;
        var days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
        labels = days;
        prices = [];
        for (var d = 0; d < days.length; d++) {
            prices.push(parseFloat((base * (1 - pct + (pct * d / 6))).toFixed(4)));
        }
    }

    var isUp = prices[prices.length - 1] >= prices[0];
    var color = isUp ? "#68d391" : "#fc8181";
    var fill = isUp ? "rgba(104,211,145,0.1)" : "rgba(252,129,129,0.1)";

    charts[id] = new Chart(canvas.getContext("2d"), {
        type: "line",
        data: {
            labels: labels,
            datasets: [{
                label: "Price USD",
                data: prices,
                borderColor: color,
                backgroundColor: fill,
                borderWidth: 2,
                pointRadius: 2,
                fill: true,
                tension: 0.4
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { display: false } },
            scales: {
                x: { ticks: { color: "#718096", font: { size: 9 }, maxTicksLimit: 6 }, grid: { color: "#2d3748" } },
                y: {
                    ticks: {
                        color: "#718096", font: { size: 9 },
                        callback: function (v) {
                            return v >= 1000 ? "$" + (v / 1000).toFixed(1) + "K" : "$" + v.toFixed(2);
                        }
                    },
                    grid: { color: "#2d3748" }
                }
            }
        }
    });
}

async function drawVolumeChart(coin) {
    var id = "vc-" + coin.symbol;
    var canvas = document.getElementById(id);
    if (!canvas) return;
    if (charts[id]) { charts[id].destroy(); delete charts[id]; }

    var labels = [];
    var volumes = [];

    try {
        var res = await fetch(API + "/history?symbol=" + coin.symbol + "&limit=20");
        if (res.ok) {
            var hist = await res.json();
            if (hist.length > 1) {
                for (var i = 0; i < hist.length; i++) {
                    labels.push(fmtTimeShort(hist[i].timestamp));
                    volumes.push(hist[i].volume);
                }
            }
        }
    } catch (e) {}

    if (volumes.length <= 1) {
        var days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
        labels = days;
        volumes = [];
        for (var d = 0; d < days.length; d++) {
            volumes.push(Math.floor(Math.random() * coin.volume * 0.5 + coin.volume * 0.75));
        }
    }

    charts[id] = new Chart(canvas.getContext("2d"), {
        type: "bar",
        data: {
            labels: labels,
            datasets: [{
                label: "Volume",
                data: volumes,
                backgroundColor: "rgba(100, 150, 255, 0.6)",
                borderColor: "#6496ff",
                borderWidth: 1
            }]
        },
        options: {
            responsive: true,
            maintainAspectRatio: false,
            plugins: { legend: { display: false } },
            scales: {
                x: { ticks: { color: "#718096", font: { size: 9 }, maxTicksLimit: 6 }, grid: { color: "#2d3748" } },
                y: {
                    ticks: {
                        color: "#718096", font: { size: 9 },
                        callback: function (v) {
                            return fmtVol(v);
                        }
                    },
                    grid: { color: "#2d3748" }
                }
            }
        }
    });
}

document.addEventListener("DOMContentLoaded", function () {
    loadMarkets();
    setInterval(loadMarkets, 60000);
});