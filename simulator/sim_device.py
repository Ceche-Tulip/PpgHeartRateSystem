"""
Mock PPG Signal Simulator
Generates realistic photoplethysmography (PPG) signals and transmits to backend.

PPG Signal Components:
    - AC component (1~3 Hz): Heart rate signal, baseline around 62 BPM
  - DC baseline drift (0.2 Hz): Respiration-induced changes
  - Gaussian white noise
    - Sampling rate: configurable (default 50 Hz)
  - Samples per transmission: configurable (default 50 points)
"""

import numpy as np
import requests
import time
from datetime import datetime
import logging

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# ========== 可配置参数 ==========
SAMPLE_RATE = 50          # Hz，采样率（改为50Hz）
SAMPLES_PER_BATCH = 50    # 每批发送的样本点数
# 自动计算发送间隔（秒）= 点数 / 采样率
SEND_INTERVAL = SAMPLES_PER_BATCH / SAMPLE_RATE

# PPG 信号生理参数（更真实的变化）
BASE_HEART_RATE = 68      # BPM（更自然的基础心率）
HEART_RATE_HZ = BASE_HEART_RATE / 60.0
RESPIRATION_FREQ = 0.25   # Hz（呼吸频率）
RESPIRATION_VARIATION = 0.08
HEART_RATE_SLOW_WAVE_AMPLITUDE = 5.0   # BPM，慢速生理波动幅度
HEART_RATE_FAST_WAVE_AMPLITUDE = 2.0   # BPM，短周期轻微波动幅度
HEART_RATE_RESPONSE = 0.08            # 当前心率向目标心率收敛的速度
HEART_RATE_JITTER_STD = 0.20          # BPM，单采样随机抖动
HEART_RATE_MIN = 58.0                  # 正常波动下限
HEART_RATE_MAX = 88.0                  # 正常波动上限
NOISE_STD_BASE = 0.08     # 基础噪声标准差
NOISE_STD_VARIATION = 0.04  # 噪声变化范围

# 后端地址和用户ID
BACKEND_URL = "http://localhost:8000/api/device/push"
TARGET_USER_ID = 1
REQUEST_TIMEOUT = 2.0     # 请求超时秒数
# ================================


class PPGSimulator:
    """Mock PPG signal generator."""
    
    def __init__(self, sample_rate=SAMPLE_RATE, user_id=TARGET_USER_ID):
        self.sample_rate = sample_rate
        self.user_id = user_id
        self.time_elapsed = 0.0          # 全局时间（秒）
        self.base_time_ms = int(datetime.now().timestamp() * 1000)
        self.current_bpm = float(BASE_HEART_RATE)
        self.hr_phase = 0.0
        self.phase = 0.0
        
    def generate_signal(self, duration):
        """
        生成指定时长的 PPG 信号。
        
        Args:
            duration (float): 时长（秒）
        
        Returns:
            np.ndarray: 信号数组，长度 = duration * sample_rate
        """
        num_samples = int(duration * self.sample_rate)
        t = np.linspace(0, duration, num_samples, endpoint=False)
        t_global = self.time_elapsed + t
        
        # 心率目标值：叠加慢速生理波动与短周期轻微波动，让数值呈正常幅度起伏
        dt = 1.0 / self.sample_rate
        bpm_series = np.zeros(num_samples)
        bpm_targets = np.zeros(num_samples)
        for i in range(num_samples):
            slow_wave = HEART_RATE_SLOW_WAVE_AMPLITUDE * np.sin(2 * np.pi * 0.045 * t_global[i])
            fast_wave = HEART_RATE_FAST_WAVE_AMPLITUDE * np.sin(2 * np.pi * 0.12 * t_global[i] + self.hr_phase)
            target_bpm = BASE_HEART_RATE + slow_wave + fast_wave
            self.hr_phase += 0.0025

            drift = (target_bpm - self.current_bpm) * HEART_RATE_RESPONSE
            jitter = np.random.normal(0, HEART_RATE_JITTER_STD)
            self.current_bpm += drift + jitter
            self.current_bpm = float(np.clip(self.current_bpm, HEART_RATE_MIN, HEART_RATE_MAX))
            bpm_targets[i] = target_bpm
            bpm_series[i] = self.current_bpm

        heart_rate_hz = bpm_series / 60.0
        phase_step = 2 * np.pi * heart_rate_hz * dt
        phase = self.phase + np.cumsum(phase_step)
        self.phase = float(phase[-1] % (2 * np.pi))

        # AC分量：主谐波 + 二次谐波 + 三次谐波（更复杂的心跳形状）
        ac_component = (
            0.52 * np.sin(phase) +
            0.20 * np.sin(2 * phase + 0.35) +
            0.07 * np.sin(3 * phase + 0.9)
        )
        
        # DC分量：基线 + 呼吸漂移 + 缓慢走漂
        respiration_phase = np.sin(2 * np.pi * RESPIRATION_FREQ * t_global)
        respiration_amplitude = 10 + 2.5 * np.sin(2 * np.pi * RESPIRATION_VARIATION * t_global)
        baseline_walk = np.cumsum(np.random.normal(0, 0.015, num_samples))
        dc_component = 100 + respiration_amplitude * respiration_phase + baseline_walk
        
        # 动态噪声（随时间变化，模拟传感器接触变化）
        noise_modulation = NOISE_STD_BASE + NOISE_STD_VARIATION * np.sin(2 * np.pi * 0.06 * t_global)
        noise = np.random.normal(0, 1, num_samples)
        noise *= noise_modulation
        
        signal = dc_component + ac_component + noise

        logger.info(
            "[生成] 批次信号完成: samples=%d, bpm_mean=%.2f, bpm_min=%.2f, bpm_max=%.2f, target_mean=%.2f",
            num_samples,
            float(np.mean(bpm_series)),
            float(np.min(bpm_series)),
            float(np.max(bpm_series)),
            float(np.mean(bpm_targets)),
        )
        
        # 更新全局时间
        self.time_elapsed += duration
        return signal
    
    def get_timestamp_ms(self):
        """返回当前毫秒级时间戳（用于标记这一批数据的起始时刻）"""
        return int(datetime.now().timestamp() * 1000)


def send_data(signal_data, user_id, timestamp_ms):
    """
    将一批数据发送给后端。
    
    Returns:
        bool: 是否发送成功
    """
    payload = {
        "target_user_id": user_id,
        "timestamp": timestamp_ms,
        "sample_rate": SAMPLE_RATE,
        "data": signal_data.tolist() if isinstance(signal_data, np.ndarray) else signal_data
    }
    
    try:
        response = requests.post(BACKEND_URL, json=payload, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        logger.info(
            "[发送] 成功: samples=%d, status=%s, response=%s",
            len(signal_data),
            response.status_code,
            response.text[:120].replace("\n", " "),
        )
        return True
    except requests.exceptions.ConnectionError:
        logger.error("[发送] 连接失败: 无法连接后端 %s，请检查服务是否运行", BACKEND_URL)
        return False
    except requests.exceptions.Timeout:
        logger.error("[发送] 超时: 请求超时（%s秒）", REQUEST_TIMEOUT)
        return False
    except requests.exceptions.RequestException as e:
        logger.error("[发送] 请求错误: %s", e)
        return False
    except Exception as e:
        logger.error("[发送] 未知错误: %s", e)
        return False


def main():
    logger.info("=" * 60)
    logger.info("PPG 信号模拟器启动")
    logger.info(f"后端地址: {BACKEND_URL}")
    logger.info(f"目标用户ID: {TARGET_USER_ID}")
    logger.info(f"采样率: {SAMPLE_RATE} Hz")
    logger.info(f"每批样本点数: {SAMPLES_PER_BATCH}")
    logger.info(f"发送间隔: {SEND_INTERVAL:.3f} 秒")
    logger.info(f"基础心率: {BASE_HEART_RATE} BPM ({BASE_HEART_RATE/60:.2f} Hz)")
    logger.info("心率范围: 58 ~ 88 BPM（慢速生理波动 + 短周期轻微波动）")
    logger.info("日志分组: [生成] 心率统计 / [发送] 结果 / [批次] 总结")
    logger.info(f"信号质量: SNR 会动态变化（噪声模型已改进）")
    logger.info("=" * 60)
    
    simulator = PPGSimulator(sample_rate=SAMPLE_RATE, user_id=TARGET_USER_ID)
    
    try:
        batch_num = 0
        while True:
            batch_num += 1
            
            # 生成恰好 SAMPLES_PER_BATCH 个点的信号（时长 = SEND_INTERVAL）
            signal = simulator.generate_signal(SEND_INTERVAL)
            
            # 当前批次开始的时间戳（毫秒）
            timestamp_ms = simulator.get_timestamp_ms()

            logger.info(
                "[批次 %d] 准备发送: timestamp=%d, samples=%d, interval=%.3fs",
                batch_num,
                timestamp_ms,
                len(signal),
                SEND_INTERVAL,
            )
            
            # 发送
            success = send_data(signal, TARGET_USER_ID, timestamp_ms)
            
            if success:
                logger.info(f"[批次 {batch_num}] 状态: 发送完成")
            else:
                logger.warning(f"[批次 {batch_num}] 状态: 发送失败，将重试下一批...")
            
            # 等待下一个批次（保证整体发送速率与生成速率一致）
            time.sleep(SEND_INTERVAL)
    
    except KeyboardInterrupt:
        logger.info("\n模拟器被用户中断")
    except Exception as e:
        logger.error(f"致命错误: {e}")
        raise


if __name__ == "__main__":
    main()