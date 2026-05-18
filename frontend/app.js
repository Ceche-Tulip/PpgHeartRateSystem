const { createApp, ref, computed, onMounted, onUnmounted, nextTick, watch } = Vue;

const resolveApiBase = () => {
    const explicit = window.__PPG_API_BASE__;
    if (explicit) return explicit;

    const origin = window.location.origin;
    if (!origin || origin === 'null') return 'http://127.0.0.1:8000';
    if (origin.includes(':8000')) return origin;
    if (origin.includes(':8080')) return origin.replace(':8080', ':8000');
    return 'http://127.0.0.1:8000';
};

const API_BASE = resolveApiBase();
const apiUrl = (path) => `${API_BASE}${path}`;

createApp({
    template: `
        <div class="container mx-auto max-w-[1600px]">
            <div class="mb-8">
                <h1 class="text-4xl font-bold text-white mb-2">PPG Heart Rate Monitor</h1>
                <p class="text-slate-300">Real-time Photoplethysmography Signal Visualization & Analysis</p>
            </div>

            <div class="bg-white rounded-t-xl shadow-xl p-6 mb-0 border-b border-slate-200">
                <div class="flex gap-8">
                    <button
                        @click="currentTab = 'realtime'"
                        :class="['pb-4 font-semibold transition-all', currentTab === 'realtime' ? 'tab-active' : 'tab-inactive']"
                    >
                        📊 实时监控
                    </button>
                    <button
                        @click="switchToHistory"
                        :class="['pb-4 font-semibold transition-all', currentTab === 'history' ? 'tab-active' : 'tab-inactive']"
                    >
                        📈 历史分析
                    </button>
                    <button
                        @click="switchToProfile"
                        :class="['pb-4 font-semibold transition-all', currentTab === 'profile' ? 'tab-active' : 'tab-inactive']"
                    >
                        👤 个人概览
                    </button>
                </div>
            </div>

            <div v-show="currentTab === 'realtime'" class="bg-white rounded-b-xl shadow-xl p-6 mb-6">
                <div class="card-soft p-6 mb-6">
                    <div class="flex items-center justify-between flex-wrap gap-4">
                        <div>
                            <h2 class="text-lg font-semibold text-gray-800 mb-2">连接状态</h2>
                            <div class="flex items-center">
                                <div :class="['w-3 h-3 rounded-full', statusColorClass, connectionStatusAnimationClass]"></div>
                                <span class="ml-3 font-medium" :class="statusColorClass">{{ connectionStatus }}</span>
                                <span class="status-badge" :class="connectionStatusClass">{{ connectionStatusLabel }}</span>
                            </div>
                            <div class="mt-2 text-sm" :class="backendStatusClass">
                                {{ backendStatus }}
                            </div>
                        </div>

                        <div>
                            <p class="text-sm text-gray-600 mb-2">用户 ID: <span class="font-bold mono">{{ userId }}</span></p>
                            <p class="text-sm text-gray-600">数据点: <span class="font-bold mono">{{ sampleCount }}</span></p>
                        </div>

                        <div class="flex gap-3">
                            <button
                                @click="toggleConnection"
                                :disabled="isConnecting"
                                :class="[
                                    'px-6 py-2 rounded-lg font-semibold transition-all',
                                    isConnected
                                        ? 'bg-red-500 hover:bg-red-600 text-white disabled:opacity-50'
                                        : 'bg-sky-500 hover:bg-sky-600 text-white disabled:opacity-50'
                                ]"
                            >
                                {{ isConnecting ? 'Connecting...' : (isConnected ? '断开连接' : '连接') }}
                            </button>
                        </div>
                    </div>
                </div>

                <div class="card-soft p-6 mb-6">
                    <div class="flex items-center justify-between flex-wrap gap-4">
                        <div>
                            <h2 class="text-lg font-semibold text-gray-800 mb-2">录制控制</h2>
                            <div class="flex items-center" v-if="isRecording">
                                <div class="w-3 h-3 rounded-full bg-red-500 pulse-record"></div>
                                <span class="ml-3 font-medium text-red-600">录制中... ({{ recordingDuration }}s)</span>
                                <span class="status-badge status-recording">Recording</span>
                            </div>
                            <div class="flex items-center" v-else>
                                <div class="w-3 h-3 rounded-full bg-gray-400"></div>
                                <span class="ml-3 font-medium text-gray-600">未录制</span>
                            </div>
                        </div>

                        <div class="flex gap-3">
                            <button
                                @click="startRecording"
                                :disabled="!isConnected || isRecording || recordingLoading"
                                :class="['px-6 py-2 rounded-lg font-semibold transition-all bg-emerald-500 hover:bg-emerald-600 text-white disabled:opacity-50']"
                            >
                                {{ recordingLoading && !isRecording ? '启动中...' : '开始录制' }}
                            </button>
                            <button
                                @click="stopRecording"
                                :disabled="!isRecording || recordingLoading"
                                :class="['px-6 py-2 rounded-lg font-semibold transition-all bg-red-500 hover:bg-red-600 text-white disabled:opacity-50']"
                            >
                                {{ recordingLoading && isRecording ? '停止中...' : '停止录制' }}
                            </button>
                        </div>
                    </div>
                </div>

                <!-- HR Card and Signal Quality Gauge -->
                <div class="grid grid-cols-1 md:grid-cols-2 gap-4 mb-6">
                    <div class="bg-gradient-to-br from-pink-50 to-red-50 rounded-xl shadow p-6 border-2 border-pink-200">
                        <div class="flex items-center justify-between gap-4">
                            <div>
                                <p class="text-sm text-gray-700 font-medium">❤️ 实时心率</p>
                                <h2 :class="['text-5xl font-bold mono mt-2', hrStatusClass]">
                                    {{ currentHR !== null ? currentHR : '--' }}
                                </h2>
                                <p class="text-xs text-gray-600 mt-2">BPM</p>
                                <p class="text-xs text-gray-500 mt-1" v-if="currentHRInstant !== null">
                                    瞬时值：{{ currentHRInstant }} BPM
                                </p>
                            </div>
                            <div id="hr-sparkline" style="width: 140px; height: 60px;"></div>
                        </div>
                    </div>

                    <div class="bg-white rounded-xl shadow p-6 border-2 border-blue-200">
                        <div class="flex items-center justify-between gap-6">
                            <div class="flex-1">
                                <p class="text-sm text-gray-700 font-medium">📊 信号质量</p>
                                <div class="flex items-baseline gap-2 mt-2">
                                    <p class="text-4xl font-bold mono" :class="qualityStatusClass">
                                        {{ signalQuality !== null ? signalQuality.toFixed(1) : '--' }}
                                    </p>
                                    <span class="text-sm text-gray-600">dB</span>
                                </div>
                                <p class="text-sm mt-2 font-medium" :class="qualityLabelClass">
                                    {{ qualityLabel }}
                                </p>
                            </div>
                            <div id="quality-gauge" style="width: 180px; height: 180px;"></div>
                        </div>
                    </div>
                </div>

                <!-- HRV Card -->
                <div class="bg-white rounded-xl shadow p-6 border-2 border-purple-200 mb-6">
                    <div class="flex items-center justify-between">
                        <div>
                            <p class="text-sm text-gray-700 font-medium">💓 心率变异性</p>
                            <div class="flex items-baseline gap-2 mt-2">
                                <p class="text-4xl font-bold mono text-purple-600">
                                    {{ currentHRV !== null ? currentHRV.toFixed(1) : '--' }}
                                </p>
                                <span class="text-sm text-gray-600">ms</span>
                            </div>
                            <p class="text-xs text-gray-500 mt-2">RMSSD 指标 | 每 30 秒更新</p>
                        </div>
                        <div class="text-right">
                            <p class="text-xs text-gray-600">状态：</p>
                            <p :class="['text-sm font-medium mt-1', currentHRV && currentHRV > 30 ? 'text-green-600' : (currentHRV && currentHRV > 20 ? 'text-yellow-600' : 'text-gray-500')]">
                                {{ currentHRV ? (currentHRV > 30 ? '良好' : (currentHRV > 20 ? '中等' : '偏低')) : '等待' }}
                            </p>
                        </div>
                    </div>
                </div>

                <div class="bg-white rounded-xl shadow-lg p-6 mb-6 overflow-hidden">
                    <h2 class="text-lg font-semibold text-gray-800 mb-4">PPG 信号波形</h2>
                    <div ref="chartContainer" class="chart-container"></div>
                </div>

                <div class="grid grid-cols-1 md:grid-cols-3 gap-4">
                    <div class="bg-white rounded-xl shadow p-4">
                        <p class="text-gray-600 text-sm">最大值</p>
                        <p class="text-2xl font-bold text-sky-600 mono">{{ maxValue.toFixed(2) }}</p>
                    </div>
                    <div class="bg-white rounded-xl shadow p-4">
                        <p class="text-gray-600 text-sm">最小值</p>
                        <p class="text-2xl font-bold text-sky-600 mono">{{ minValue.toFixed(2) }}</p>
                    </div>
                    <div class="bg-white rounded-xl shadow p-4">
                        <p class="text-gray-600 text-sm">平均值</p>
                        <p class="text-2xl font-bold text-sky-600 mono">{{ avgValue.toFixed(2) }}</p>
                    </div>
                </div>
            </div>

            <div v-show="currentTab === 'history'" class="bg-white rounded-b-xl shadow-xl p-6 mb-6">
                <div class="grid grid-cols-1 lg:grid-cols-3 gap-6 min-w-0">
                    <div class="lg:col-span-1 min-w-0">
                        <h2 class="text-lg font-semibold text-gray-800 mb-4">录制记录</h2>
                        <div v-if="historyLoading" class="text-gray-500 text-center py-8"><p>加载中...</p></div>
                        <div v-else-if="recordList.length === 0" class="text-gray-500 text-center py-8"><p>暂无记录</p></div>
                        <div v-else class="border rounded-lg overflow-hidden bg-white">
                            <table class="record-table">
                                <thead>
                                    <tr>
                                        <th>ID</th>
                                        <th>数据点</th>
                                    </tr>
                                </thead>
                                <tbody>
                                    <tr
                                        v-for="record in recordList"
                                        :key="record.id"
                                        @click="selectRecord(record)"
                                        :class="selectedRecord && selectedRecord.id === record.id ? 'record-selected' : ''"
                                    >
                                        <td class="font-medium mono">#{{ record.id }}</td>
                                        <td class="mono">{{ record.point_count }}</td>
                                    </tr>
                                </tbody>
                            </table>
                        </div>
                    </div>

                    <div class="lg:col-span-2 min-w-0">
                        <div v-if="selectedRecord" class="min-w-0">
                            <h2 class="text-lg font-semibold text-gray-800 mb-4">记录详情 #{{ selectedRecord.id }}</h2>

                            <div class="bg-gray-50 rounded-lg p-4 mb-6">
                                <div class="grid grid-cols-2 gap-4">
                                    <div>
                                        <p class="text-sm text-gray-600">用户 ID</p>
                                        <p class="text-lg font-bold mono">{{ selectedRecord.user_id }}</p>
                                    </div>
                                    <div>
                                        <p class="text-sm text-gray-600">数据点数</p>
                                        <p class="text-lg font-bold mono">{{ selectedRecord.point_count }}</p>
                                    </div>
                                    <div>
                                        <p class="text-sm text-gray-600">采样率</p>
                                        <p class="text-lg font-bold mono">{{ selectedRecord.sample_rate }} Hz</p>
                                    </div>
                                    <div>
                                        <p class="text-sm text-gray-600">时长</p>
                                        <p class="text-lg font-bold mono">{{ ((selectedRecord.end_ts_ms - selectedRecord.start_ts_ms) / 1000).toFixed(1) }}s</p>
                                    </div>
                                    <div class="col-span-2">
                                        <p class="text-sm text-gray-600">记录时间</p>
                                        <p class="text-sm text-gray-800">{{ formatRecordTime(selectedRecord) }}</p>
                                    </div>
                                </div>
                            </div>

                            <!-- Export Button -->
                            <div class="mb-6">
                                <button
                                    @click="exportRecord(selectedRecord.id)"
                                    :disabled="exportingRecordId === selectedRecord.id"
                                    class="px-6 py-2 rounded-lg font-semibold bg-green-500 hover:bg-green-600 text-white transition disabled:opacity-50"
                                >
                                    {{ exportingRecordId === selectedRecord.id ? '导出中...' : '📥 导出为 CSV' }}
                                </button>
                            </div>

                            <div v-if="historyChartLoading" class="text-center py-8 text-gray-500"><p>加载数据中...</p></div>
                            <div v-else-if="historyChartData.length > 0" class="min-w-0">
                                <h3 class="text-md font-semibold text-gray-800 mb-4">波形数据（支持缩放和平移）</h3>
                                <div ref="historyChartContainer" class="chart-container"></div>
                            </div>
                        </div>
                        <div v-else class="text-gray-500 text-center py-8"><p>请选择一条记录查看详情</p></div>
                    </div>
                </div>
            </div>

            <div v-show="currentTab === 'profile'" class="bg-white rounded-b-xl shadow-xl p-6 mb-6">
                <div class="flex items-center justify-between flex-wrap gap-4 mb-6">
                    <div>
                        <h2 class="text-lg font-semibold text-gray-800">用户概览</h2>
                        <p class="text-sm text-gray-500">基于当前本地记录的统计</p>
                    </div>
                    <button
                        @click="loadRecordList"
                        class="px-4 py-2 rounded-lg font-semibold bg-slate-100 hover:bg-slate-200 text-slate-700 transition"
                    >
                        刷新数据
                    </button>
                </div>

                <div class="grid grid-cols-1 md:grid-cols-3 gap-4 mb-6">
                    <div class="bg-white rounded-xl shadow p-4">
                        <p class="text-gray-600 text-sm">用户 ID</p>
                        <p class="text-2xl font-bold text-slate-800 mono">{{ userId }}</p>
                    </div>
                    <div class="bg-white rounded-xl shadow p-4">
                        <p class="text-gray-600 text-sm">总记录数</p>
                        <p class="text-2xl font-bold text-slate-800 mono">{{ totalRecords }}</p>
                    </div>
                    <div class="bg-white rounded-xl shadow p-4">
                        <p class="text-gray-600 text-sm">累计数据点</p>
                        <p class="text-2xl font-bold text-slate-800 mono">{{ totalPoints }}</p>
                    </div>
                </div>

                <div class="bg-gray-50 rounded-xl p-5">
                    <h3 class="text-md font-semibold text-gray-800 mb-3">最近一次记录</h3>
                    <div v-if="latestRecord" class="grid grid-cols-1 md:grid-cols-2 gap-4">
                        <div>
                            <p class="text-sm text-gray-600">记录 ID</p>
                            <p class="text-lg font-bold mono">#{{ latestRecord.id }}</p>
                        </div>
                        <div>
                            <p class="text-sm text-gray-600">数据点数</p>
                            <p class="text-lg font-bold mono">{{ latestRecord.point_count }}</p>
                        </div>
                        <div>
                            <p class="text-sm text-gray-600">时长</p>
                            <p class="text-lg font-bold mono">{{ ((latestRecord.end_ts_ms - latestRecord.start_ts_ms) / 1000).toFixed(1) }}s</p>
                        </div>
                        <div>
                            <p class="text-sm text-gray-600">记录时间</p>
                            <p class="text-sm text-gray-800">{{ formatRecordTime(latestRecord) }}</p>
                        </div>
                    </div>
                    <div v-else class="text-gray-500">暂无记录</div>
                </div>
            </div>
        </div>
    `,

    setup() {
        const chartContainer = ref(null);
        const historyChartContainer = ref(null);
        let chart = null;
        let historyChart = null;

        const currentTab = ref('realtime');
        const userId = ref(1);
        const isConnected = ref(false);
        const isConnecting = ref(false);
        const connectionStatus = ref('未连接');
        const backendHealthy = ref(true);
        const backendStatus = ref('后端可用');
        let ws = null;
        let reconnectAttempts = 0;
        const maxReconnectAttempts = 10;
        let shouldReconnect = true;
        let healthCheckTimer = null;

        const isRecording = ref(false);
        const recordingLoading = ref(false);
        const recordingStartTime = ref(null);
        const recordingDuration = ref(0);
        let recordingTimer = null;

        const maxDataPoints = 500;
        const signalData = ref([]);
        const timeLabels = ref([]);
        const pendingSamples = [];
        let rafId = null;
        let playbackTimer = null;
        const playbackIntervalMs = 120;
        const playbackSampleRate = 60;
        const minPlaybackBuffer = 320;
        const maxBufferedSamples = 2000;

        const historyLoading = ref(false);
        const historyChartLoading = ref(false);
        const recordList = ref([]);
        const selectedRecord = ref(null);
        const historyChartData = ref([]);
        const exportingRecordId = ref(null);

        const sampleCount = ref(0);
        const maxValue = computed(() => (signalData.value.length === 0 ? 0 : Math.max(...signalData.value)));
        const minValue = computed(() => (signalData.value.length === 0 ? 0 : Math.min(...signalData.value)));
        const avgValue = computed(() => {
            if (signalData.value.length === 0) return 0;
            const sum = signalData.value.reduce((a, b) => a + b, 0);
            return sum / signalData.value.length;
        });

        // Heart Rate and Signal Quality metrics
        const currentHR = ref(null);
        const currentHRInstant = ref(null);
        const hrTrend = ref([]);
        const signalQuality = ref(null);
        const currentHRV = ref(null);  // RMSSD in ms
        let hrSparklineChart = null;
        let qualityGaugeChart = null;

        const totalRecords = computed(() => recordList.value.length);
        const totalPoints = computed(() => recordList.value.reduce((sum, record) => sum + record.point_count, 0));
        const latestRecord = computed(() => (recordList.value.length > 0 ? recordList.value[0] : null));

        const hrStatusClass = computed(() => {
            if (currentHR.value === null) return 'text-gray-500';
            if (currentHR.value < 60) return 'text-blue-600';
            if (currentHR.value > 100) return 'text-red-600';
            return 'text-green-600';
        });

        const qualityStatusClass = computed(() => {
            if (signalQuality.value === null) return 'text-gray-500';
            if (signalQuality.value > 15) return 'text-green-600';
            if (signalQuality.value > 8) return 'text-yellow-600';
            return 'text-red-600';
        });

        const qualityLabel = computed(() => {
            if (signalQuality.value === null) return '无数据';
            if (signalQuality.value > 15) return '优秀';
            if (signalQuality.value > 8) return '良好';
            return '较差';
        });

        const qualityLabelClass = computed(() => {
            if (signalQuality.value === null) return 'text-gray-600';
            if (signalQuality.value > 15) return 'text-green-600 font-medium';
            if (signalQuality.value > 8) return 'text-yellow-600 font-medium';
            return 'text-red-600 font-medium';
        });

        const formatRecordTime = (record) => {
            if (!record) return '--';

            if (record.start_ts_ms) {
                return new Date(record.start_ts_ms).toLocaleString('zh-CN', { hour12: false });
            }

            if (record.created_at) {
                const raw = String(record.created_at).trim();
                const hasTimezone = /Z$|[+-]\d{2}:\d{2}$/.test(raw);
                if (hasTimezone) {
                    return new Date(raw).toLocaleString('zh-CN', { hour12: false });
                }

                // 数据库存的是无时区时间，按本地时间解析，避免小时偏移
                const normalized = raw.replace('T', ' ');
                const match = normalized.match(/^(\d{4})-(\d{2})-(\d{2})\s+(\d{2}):(\d{2}):(\d{2})/);
                if (match) {
                    const [, y, m, d, hh, mm, ss] = match;
                    const localDate = new Date(
                        Number(y), Number(m) - 1, Number(d),
                        Number(hh), Number(mm), Number(ss)
                    );
                    return localDate.toLocaleString('zh-CN', { hour12: false });
                }

                return raw;
            }

            return '--';
        };

        const statusColorClass = computed(() => {
            if (isConnected.value) return 'text-green-500';
            if (isConnecting.value) return 'text-amber-500';
            return 'text-red-500';
        });

        const connectionStatusClass = computed(() => {
            if (isConnected.value) return 'status-connected';
            if (isConnecting.value) return 'status-connecting';
            return 'status-disconnected';
        });

        const connectionStatusLabel = computed(() => {
            if (isConnected.value) return '已连接';
            if (isConnecting.value) return '连接中';
            return '未连接';
        });

        const connectionStatusAnimationClass = computed(() => (isConnecting.value ? 'pulse-animation' : ''));

        const backendStatusClass = computed(() => (backendHealthy.value ? 'text-emerald-600' : 'text-amber-600'));

        const resizeCharts = () => {
            if (chart) chart.resize();
            if (historyChart) historyChart.resize();
        };

        const initChart = () => {
            if (!chart && chartContainer.value) {
                chart = echarts.init(chartContainer.value);
                chart.setOption({
                    animation: true,
                    animationDurationUpdate: 140,
                    animationEasingUpdate: 'linear',
                    grid: { left: 60, right: 30, top: 30, bottom: 40, containLabel: false },
                    xAxis: { type: 'category', data: timeLabels.value, boundaryGap: false, axisLabel: { show: false } },
                    yAxis: { type: 'value', scale: true },
                    series: [{
                        name: 'PPG Signal',
                        data: signalData.value,
                        type: 'line',
                        smooth: 0.35,
                        showSymbol: false,
                        lineStyle: { color: '#0ea5e9', width: 2 },
                        areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
                            { offset: 0, color: 'rgba(14, 165, 233, 0.30)' },
                            { offset: 1, color: 'rgba(14, 165, 233, 0)' }
                        ]) },
                        itemStyle: { borderWidth: 0 }
                    }]
                });
            }
        };

        const initHistoryChart = () => {
            if (!historyChart && historyChartContainer.value && historyChartData.value.length > 0) {
                historyChart = echarts.init(historyChartContainer.value);
                const timeData = historyChartData.value.map(d => d.timestamp_ms);
                const valueData = historyChartData.value.map(d => d.value);

                historyChart.setOption({
                    animation: true,
                    animationDurationUpdate: 220,
                    animationEasingUpdate: 'linear',
                    grid: { left: 60, right: 30, top: 30, bottom: 120, containLabel: false },
                    xAxis: { type: 'category', data: timeData, boundaryGap: false, axisLabel: { show: false } },
                    yAxis: { type: 'value', scale: true },
                    dataZoom: [{
                        type: 'slider',
                        show: true,
                        xAxisIndex: [0],
                        left: '9%',
                        right: '4%',
                        bottom: 16,
                        height: 24,
                        start: 0,
                        end: 100,
                        handleSize: 12,
                        handleStyle: { color: '#0ea5e9' },
                        showDetail: false
                    }],
                    series: [{
                        name: 'PPG Data',
                        data: valueData,
                        type: 'line',
                        smooth: true,
                        showSymbol: false,
                        lineStyle: { color: '#0ea5e9', width: 2 },
                        areaStyle: { color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
                            { offset: 0, color: 'rgba(14, 165, 233, 0.30)' },
                            { offset: 1, color: 'rgba(14, 165, 233, 0)' }
                        ]) },
                        itemStyle: { borderWidth: 0 }
                    }]
                });
            }
        };

        const initHRSparkline = () => {
            const dom = document.getElementById('hr-sparkline');
            if (!dom) return;
            if (!hrSparklineChart) {
                hrSparklineChart = echarts.init(dom);
            }
            updateHRSparkline();
        };

        const updateHRSparkline = () => {
            if (!hrSparklineChart) return;
            const option = {
                animation: false,
                grid: { left: 0, right: 0, top: 0, bottom: 0 },
                xAxis: { type: 'category', show: false },
                yAxis: { type: 'value', show: false, min: 40, max: 160 },
                series: [{
                    data: hrTrend.value,
                    type: 'line',
                    smooth: true,
                    lineStyle: { color: '#ef4444', width: 2 },
                    itemStyle: { opacity: 0 },
                    areaStyle: { color: 'rgba(239, 68, 68, 0.1)' }
                }]
            };
            hrSparklineChart.setOption(option);
        };

        const initQualityGauge = () => {
            const dom = document.getElementById('quality-gauge');
            if (!dom) return;
            if (!qualityGaugeChart) {
                qualityGaugeChart = echarts.init(dom);
            }
            updateQualityGauge();
        };

        const updateQualityGauge = () => {
            if (!qualityGaugeChart) return;
            const gaugeValue = signalQuality.value ?? -10;
            const qualityColor = gaugeValue > 15 ? '#22c55e' : (gaugeValue > 8 ? '#eab308' : '#ef4444');
            const option = {
                series: [{
                    type: 'gauge',
                    startAngle: 225,
                    endAngle: -45,
                    min: -10,
                    max: 30,
                    splitNumber: 8,
                    radius: '82%',
                    center: ['50%', '52%'],
                    data: [{ value: gaugeValue }],
                    axisLine: {
                        lineStyle: {
                            width: 12,
                            color: [
                                [0.45, '#ef4444'],  // 红色：较差（<= 8 dB）
                                [0.625, '#eab308'], // 黄色：良好（8~15 dB）
                                [1, '#22c55e']      // 绿色：优秀
                            ]
                        }
                    },
                    axisLabel: {
                        fontSize: 10,
                        distance: 10
                    },
                    splitLine: {
                        distance: 10,
                        length: 9
                    },
                    axisTick: {
                        distance: 10,
                        length: 6
                    },
                    pointer: {
                        itemStyle: { 
                            color: '#1f2937',
                            borderWidth: 2,
                            borderColor: '#ffffff'
                        },
                        length: '60%',
                        width: 5
                    },
                    detail: {
                        valueAnimation: true,
                        formatter: (value) => `${Number(value).toFixed(1)}`,
                        offsetCenter: [0, '88%'],
                        textStyle: {
                            fontSize: 11,
                            fontWeight: 'bold',
                            color: qualityColor
                        }
                    }
                }]
            };
            qualityGaugeChart.setOption(option);
        };

        const updateChart = () => {
            if (!chart) return;

            chart.setOption({
                animation: true,
                animationDurationUpdate: 140,
                animationEasingUpdate: 'linear',
                series: [{ data: signalData.value }]
            }, false, true);
        };

        const scheduleChartUpdate = () => {
            if (rafId !== null) return;
            rafId = requestAnimationFrame(() => {
                rafId = null;
                updateChart();
            });
        };

        const pushSamples = (samples) => {
            if (samples.length === 0) return;

            const next = signalData.value.slice();
            for (const value of samples) {
                if (next.length < maxDataPoints) {
                    next.push(value);
                } else {
                    next.shift();
                    next.push(value);
                }
            }

            signalData.value = next;
            sampleCount.value += samples.length;
            scheduleChartUpdate();
        };

        const startPlaybackLoop = () => {
            if (playbackTimer) return;
            playbackTimer = setInterval(() => {
                if (pendingSamples.length === 0) return;
                const chunkSize = Math.max(1, Math.round(playbackSampleRate * playbackIntervalMs / 1000));
                const batch = pendingSamples.splice(0, chunkSize);
                pushSamples(batch);
            }, playbackIntervalMs);
        };

        const ensureRealtimeChartVisible = async () => {
            await nextTick();
            setTimeout(() => {
                if (chart) {
                    chart.resize();
                    updateChart();
                }
            }, 80);
        };

        const ensureHistoryChartVisible = async () => {
            await nextTick();
            setTimeout(() => {
                if (!historyChart && historyChartData.value.length > 0) {
                    initHistoryChart();
                } else if (historyChart) {
                    historyChart.resize();
                }
            }, 80);
        };

        const getApiOptions = () => ({
            headers: { 'Content-Type': 'application/json' }
        });

        const setRecordingLocalState = (active) => {
            isRecording.value = active;
            if (!active) {
                if (recordingTimer) clearInterval(recordingTimer);
                recordingDuration.value = 0;
                recordingStartTime.value = null;
            }
        };

        const checkBackendHealth = async () => {
            const controller = new AbortController();
            const timeoutId = setTimeout(() => controller.abort(), 1500);
            try {
                const response = await fetch(apiUrl('/health'), { signal: controller.signal });
                backendHealthy.value = response.ok;
                backendStatus.value = response.ok ? '后端可用' : '后端异常';
            } catch (e) {
                backendHealthy.value = false;
                backendStatus.value = '后端未启动';
            } finally {
                clearTimeout(timeoutId);
            }
        };

        const connectWebSocket = () => {
            if (isConnected.value || isConnecting.value) {
                return;
            }

            if (!backendHealthy.value) {
                connectionStatus.value = '后端未启动';
                return;
            }

            isConnecting.value = true;
            connectionStatus.value = '连接中...';

            const wsUrl = `${API_BASE.replace(/^http/, 'ws')}/ws/realtime/${userId.value}`;

            try {
                ws = new WebSocket(wsUrl);

                ws.onopen = () => {
                    isConnected.value = true;
                    isConnecting.value = false;
                    connectionStatus.value = '已连接';
                    reconnectAttempts = 0;
                };

                ws.onmessage = (event) => {
                    try {
                        const message = JSON.parse(event.data);
                        if (message.type === 'ppg_data' && message.samples) {
                            pendingSamples.push(...message.samples);
                            if (pendingSamples.length > maxBufferedSamples) {
                                pendingSamples.splice(0, pendingSamples.length - maxBufferedSamples);
                            }
                            if (pendingSamples.length >= minPlaybackBuffer) {
                                startPlaybackLoop();
                            }
                        }
                        
                        // Process metrics if present
                        if (message.metrics) {
                            if (message.metrics.hr !== null && message.metrics.hr !== undefined) {
                                currentHR.value = Math.round(message.metrics.hr);
                                hrTrend.value.push(message.metrics.hr);
                                if (hrTrend.value.length > 60) {
                                    hrTrend.value.shift();
                                }
                                updateHRSparkline();
                            }

                            if (message.metrics.bpm_inst !== null && message.metrics.bpm_inst !== undefined) {
                                currentHRInstant.value = Math.round(message.metrics.bpm_inst);
                            }
                            
                            if (message.metrics.snr !== null && message.metrics.snr !== undefined) {
                                signalQuality.value = message.metrics.snr;
                                updateQualityGauge();
                            }
                            
                            if (message.metrics.hrv && message.metrics.hrv.rmssd !== null && message.metrics.hrv.rmssd !== undefined) {
                                currentHRV.value = message.metrics.hrv.rmssd;
                            }
                        }
                    } catch (e) {
                        console.error('Error processing message:', e);
                    }
                };

                ws.onerror = (error) => {
                    console.error('WebSocket error:', error);
                    isConnected.value = false;
                    isConnecting.value = false;
                    connectionStatus.value = '错误';
                    setRecordingLocalState(false);
                };

                ws.onclose = () => {
                    isConnected.value = false;
                    isConnecting.value = false;
                    connectionStatus.value = '未连接';
                    setRecordingLocalState(false);

                    if (shouldReconnect && reconnectAttempts < maxReconnectAttempts) {
                        const delay = Math.pow(2, reconnectAttempts) * 1000;
                        setTimeout(connectWebSocket, delay);
                        reconnectAttempts += 1;
                    }
                };
            } catch (e) {
                console.error('WebSocket connection error:', e);
                isConnected.value = false;
                isConnecting.value = false;
                connectionStatus.value = '错误';
            }
        };

        const disconnectWebSocket = () => {
            shouldReconnect = false;
            if (ws) {
                ws.close();
                ws = null;
            }
            isConnected.value = false;
            isConnecting.value = false;
            connectionStatus.value = '未连接';
            setRecordingLocalState(false);
            reconnectAttempts = maxReconnectAttempts;
        };

        const toggleConnection = () => {
            if (isConnected.value) {
                disconnectWebSocket();
            } else {
                shouldReconnect = true;
                connectWebSocket();
            }
        };

        const startRecording = async () => {
            recordingLoading.value = true;
            try {
                if (!backendHealthy.value) {
                    throw new Error('后端未启动');
                }
                const response = await fetch(apiUrl('/api/record/start'), {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ user_id: userId.value })
                });

                if (response.ok) {
                    isRecording.value = true;
                    recordingStartTime.value = Date.now();
                    recordingDuration.value = 0;

                    if (recordingTimer) clearInterval(recordingTimer);
                    recordingTimer = setInterval(() => {
                        recordingDuration.value = Math.floor((Date.now() - recordingStartTime.value) / 1000);
                    }, 1000);
                } else {
                    const detail = await response.text();
                    throw new Error(detail || `HTTP ${response.status}`);
                }
            } catch (e) {
                console.error('Error starting recording:', e);
                alert(`开始录制失败：${e.message || e}`);
            } finally {
                recordingLoading.value = false;
            }
        };

        const stopRecording = async () => {
            recordingLoading.value = true;
            try {
                if (!backendHealthy.value) {
                    throw new Error('后端未启动');
                }
                const response = await fetch(apiUrl('/api/record/stop'), {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ user_id: userId.value })
                });

                if (response.ok) {
                    setRecordingLocalState(false);
                    alert('录制已保存');
                    await loadRecordList();
                } else {
                    const detail = await response.text();
                    throw new Error(detail || `HTTP ${response.status}`);
                }
            } catch (e) {
                console.error('Error stopping recording:', e);
                alert(`停止录制失败：${e.message || e}`);
            } finally {
                recordingLoading.value = false;
            }
        };

        const exportRecord = async (recordId) => {
            exportingRecordId.value = recordId;
            try {
                const response = await fetch(apiUrl(`/api/record/export/${recordId}`));
                if (!response.ok) {
                    throw new Error(`HTTP ${response.status}`);
                }
                
                const blob = await response.blob();
                const url = window.URL.createObjectURL(blob);
                const a = document.createElement('a');
                a.href = url;
                a.download = `ppg_record_${recordId}_${new Date().toISOString().replace(/[:.]/g, '-').slice(0, -5)}.csv`;
                document.body.appendChild(a);
                a.click();
                document.body.removeChild(a);
                window.URL.revokeObjectURL(url);
                
                alert(`记录 #${recordId} 导出成功`);
            } catch (e) {
                console.error('Error exporting record:', e);
                alert(`导出失败：${e.message || e}`);
            } finally {
                exportingRecordId.value = null;
            }
        };

        const loadRecordList = async () => {
            historyLoading.value = true;
            try {
                const response = await fetch(apiUrl(`/api/record/list/${userId.value}`));
                const data = await response.json();

                if (data.status === 'success') {
                    recordList.value = data.records || [];
                    if (recordList.value.length > 0 && !selectedRecord.value) {
                        await selectRecord(recordList.value[0]);
                    }
                }
            } catch (e) {
                console.error('Error loading records:', e);
            } finally {
                historyLoading.value = false;
            }
        };

        const selectRecord = async (record) => {
            selectedRecord.value = record;
            historyChartLoading.value = true;

            try {
                const response = await fetch(apiUrl(`/api/record/data/${record.id}`));
                const data = await response.json();

                if (data.status === 'success') {
                    historyChartData.value = data.data || [];
                    if (historyChart) {
                        historyChart.dispose();
                        historyChart = null;
                    }

                    await nextTick();
                    setTimeout(() => initHistoryChart(), 80);
                }
            } catch (e) {
                console.error('Error loading record data:', e);
            } finally {
                historyChartLoading.value = false;
            }
        };

        const switchToHistory = async () => {
            currentTab.value = 'history';
            if (recordList.value.length === 0) {
                await loadRecordList();
            } else if (selectedRecord.value && historyChartData.value.length > 0) {
                await nextTick();
                setTimeout(() => initHistoryChart(), 80);
            }
        };

        const switchToProfile = async () => {
            currentTab.value = 'profile';
            if (recordList.value.length === 0) {
                await loadRecordList();
            }
        };

        onMounted(() => {
            timeLabels.value = Array.from({ length: maxDataPoints }, (_, i) => i + 1);
            signalData.value = Array.from({ length: maxDataPoints }, () => 0);
            initChart();
            initHRSparkline();
            initQualityGauge();
            window.addEventListener('resize', resizeCharts);
            checkBackendHealth();
            healthCheckTimer = setInterval(checkBackendHealth, 5000);
            connectWebSocket();
            loadRecordList();
        });

        onUnmounted(() => {
            disconnectWebSocket();
            if (recordingTimer) clearInterval(recordingTimer);
            if (playbackTimer) clearInterval(playbackTimer);
            if (healthCheckTimer) clearInterval(healthCheckTimer);
            if (rafId !== null) cancelAnimationFrame(rafId);
            window.removeEventListener('resize', resizeCharts);
            if (chart) chart.dispose();
            if (historyChart) historyChart.dispose();
            if (hrSparklineChart) hrSparklineChart.dispose();
            if (qualityGaugeChart) qualityGaugeChart.dispose();
        });

        watch(currentTab, async (tab) => {
            if (tab === 'realtime') {
                await ensureRealtimeChartVisible();
            }

            if (tab === 'history') {
                await ensureHistoryChartVisible();
            }
        });

        return {
            currentTab,
            chartContainer,
            historyChartContainer,
            userId,
            isConnected,
            isConnecting,
            connectionStatus,
            connectionStatusLabel,
            connectionStatusClass,
            statusColorClass,
            connectionStatusAnimationClass,
            backendHealthy,
            backendStatus,
            backendStatusClass,
            sampleCount,
            maxValue,
            minValue,
            avgValue,
            currentHR,
            currentHRInstant,
            hrStatusClass,
            signalQuality,
            qualityStatusClass,
            qualityLabel,
            qualityLabelClass,
            currentHRV,
            totalRecords,
            totalPoints,
            latestRecord,
            formatRecordTime,
            toggleConnection,
            isRecording,
            recordingLoading,
            recordingDuration,
            startRecording,
            stopRecording,
            historyLoading,
            historyChartLoading,
            recordList,
            selectedRecord,
            historyChartData,
            exportingRecordId,
            loadRecordList,
            selectRecord,
            exportRecord,
            switchToHistory,
            switchToProfile,
        };
    }
}).mount('#app');