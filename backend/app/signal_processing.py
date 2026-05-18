"""
PPG Signal Processing Module
处理 PPG 信号的峰值检测、心率估计、信号质量评估等
"""

import numpy as np
from collections import deque
from typing import Optional, Tuple, Dict
import logging
from .config import HR_EMA_ALPHA


class SignalProcessor:
    """
    实时PPG信号处理器
    支持：
    - 峰值检测与 RR 间隔计算
    - 实时心率估计
    - 信号噪声比（SNR）计算
    - 心率变异性（HRV）指标计算
    - FFT频谱分析
    """
    
    def __init__(self, sample_rate: int = 50, debug: bool = False):
        """
        初始化处理器
        
        Args:
            sample_rate: 采样率（Hz），默认50Hz
        """
        self.sample_rate = sample_rate
        
        # RR 间隔缓冲区（储存相邻峰值之间的采样点数）
        self.rr_intervals = deque(maxlen=100)
        
        # 信号缓冲区（用于FFT计算，1024个点）
        self.signal_buffer = deque(maxlen=2048)
        
        # 噪声估计缓冲区（512个点）
        self.noise_buffer = deque(maxlen=512)
        
        # 用于峰值检测的前一个点
        self.prev_value = None
        self.prev_prev_value = None
        
        # 峰值阈值（自适应）初始值应该能检测到有效的峰值
        # 信号范围通常在85-115之间，峰值应该在平均值上方
        self.peak_threshold = 105
        
        # 最后一个检测到的峰值时刻（采样点计数）
        self.last_peak_sample_count = 0
        self.total_sample_count = 0
        
        # 最小RR间隔（采样点数），防止谐波/噪声造成双峰误检
        # 默认按最大110 BPM设置，避免心率在130附近被锁定
        self.min_rr_samples = int(self.sample_rate * 60 / 110)
        self.max_rr_samples = int(self.sample_rate * 60 / 40)  # 最低40 BPM

        # 心率平滑状态，减少离散跳变
        self.hr_ema: Optional[float] = None
        # last raw and smoothed bpm for debugging
        self.last_bpm_raw: Optional[float] = None
        self.last_bpm_ema: Optional[float] = None
        # last instantaneous bpm per beat
        self.last_bpm_inst: Optional[float] = None

        # debug flag
        self.debug = bool(debug)

        self.logger = logging.getLogger(__name__)
        # EMA alpha (weight for newest beat)
        try:
            self.ema_alpha = float(HR_EMA_ALPHA)
        except Exception:
            self.ema_alpha = 0.30
        
        # HRV 计算周期计数器
        self.hrv_sample_counter = 0
        self.hrv_compute_interval = 1500  # 30秒 @ 50Hz
        
        # FFT计算周期计数器
        self.fft_sample_counter = 0
        self.fft_compute_interval = 1024
    
    def process_sample(self, value: float) -> None:
        """
        处理单个采样点
        
        Args:
            value: 采样值
        """
        # 更新总采样点计数
        self.total_sample_count += 1
        
        # 更新缓冲区
        self.signal_buffer.append(value)
        self.noise_buffer.append(value)
        
        # 检测峰值（三点检测）+ 最小间隔约束
        if self.prev_value is not None and self.prev_prev_value is not None:
            # 检查是否是局部峰值且超过阈值
            is_peak = (self.prev_prev_value < self.prev_value > value and
                       self.prev_value > self.peak_threshold)
            
            # 检查与上次峰值的间隔是否足够（动态下限）
            if is_peak and self.last_peak_sample_count > 0:
                interval = self.total_sample_count - self.last_peak_sample_count
                dynamic_min = self.min_rr_samples
                if len(self.rr_intervals) >= 5:
                    median_rr = float(np.median(np.array(self.rr_intervals, dtype=float)[-8:]))
                    dynamic_min = max(dynamic_min, int(0.55 * median_rr))
                if interval >= dynamic_min:
                    self._on_peak_detected()
            elif is_peak and self.last_peak_sample_count == 0:
                # 第一个峰值，直接记录
                self._on_peak_detected()
        
        self.prev_prev_value = self.prev_value
        self.prev_value = value
        
        # 更新计数器
        self.hrv_sample_counter += 1
        self.fft_sample_counter += 1
    
    def _on_peak_detected(self) -> None:
        """
        内部方法：峰值被检测到时调用
        用于计算RR间隔（相邻峰值之间的采样点数）
        """
        if self.last_peak_sample_count > 0:
            # 计算本次峰值与上次峰值之间的采样点数
            rr_samples = self.total_sample_count - self.last_peak_sample_count

            # 过短通常是噪声触发，直接丢弃但不更新 last_peak
            if rr_samples < self.min_rr_samples:
                if self.debug:
                    try:
                        self.logger.info(f"Dropped short RR: rr_samples={rr_samples}, min_rr={self.min_rr_samples}")
                    except Exception:
                        pass
                return

            # 过长通常是漏检导致，不计入RR，但更新时间基准避免持续失真
            if rr_samples > self.max_rr_samples:
                self.last_peak_sample_count = self.total_sample_count
                return

            self.rr_intervals.append(rr_samples)
            # compute instantaneous bpm for this beat
            try:
                self.last_bpm_inst = 60.0 * self.sample_rate / float(rr_samples)
            except Exception:
                self.last_bpm_inst = None

            if self.debug:
                try:
                    self.logger.info(
                        f"Peak detected: rr_samples={rr_samples}, bpm_inst={self.last_bpm_inst:.2f}, total_samples={self.total_sample_count}, "
                        f"min_rr={self.min_rr_samples}, max_rr={self.max_rr_samples}, peak_threshold={self.peak_threshold:.2f}"
                    )
                except Exception:
                    pass
        
        self.last_peak_sample_count = self.total_sample_count
        
        # 更新自适应阈值
        if len(self.signal_buffer) > 50:
            max_val = max(self.signal_buffer) if self.signal_buffer else 100
            min_val = min(self.signal_buffer) if self.signal_buffer else 50
            self.peak_threshold = (max_val + min_val) / 2 + (max_val - min_val) / 4
    
    def calculate_hr(self) -> Optional[float]:
        """
        计算当前心率（BPM）
        
        基于最近的RR间隔（采样点数）计算每分钟心跳数
        需要至少2个RR间隔用于计算趋势
        
        Returns:
            当前BPM，如果数据不足返回None
        """
        if len(self.rr_intervals) < 3:
            return None
        
        try:
            rr_intervals = np.array(list(self.rr_intervals), dtype=float)

            # 使用最近12个RR间隔，兼顾响应速度与稳定性
            recent = rr_intervals[-12:] if len(rr_intervals) >= 12 else rr_intervals

            # 生理范围过滤（40~180 BPM）
            valid = recent[(recent >= self.min_rr_samples) & (recent <= self.max_rr_samples)]
            if len(valid) < 3:
                return None

            # MAD鲁棒去异常，减少漏检/误检带来的突变
            median_rr = np.median(valid)
            mad = np.median(np.abs(valid - median_rr))
            if mad > 1e-6:
                cleaned = valid[np.abs(valid - median_rr) <= 2.5 * mad]
                if len(cleaned) >= 3:
                    valid = cleaned

            rr_samples = float(np.mean(valid))
            bpm_raw = 60.0 * self.sample_rate / rr_samples
            # store raw for debug
            self.last_bpm_raw = float(bpm_raw)
            # store raw for debug
            self.last_bpm_raw = float(bpm_raw)

            # 一阶EMA平滑，减少档位跳变
            if self.hr_ema is None:
                self.hr_ema = bpm_raw
            else:
                # use configurable EMA alpha (weight for newest value)
                self.hr_ema = (1.0 - self.ema_alpha) * self.hr_ema + self.ema_alpha * bpm_raw
            self.last_bpm_ema = float(self.hr_ema)
            bpm = float(np.clip(self.hr_ema, 40, 180))

            # 频域交叉校验：当峰值法被谐波误触发时，回退到主频估计
            bpm_fft = self._estimate_hr_from_spectrum()
            if bpm_fft is not None and abs(bpm - bpm_fft) > 18.0:
                bpm = float(0.7 * bpm_fft + 0.3 * bpm)
                self.hr_ema = bpm

            if self.debug:
                try:
                    self.logger.info(
                        f"HR calc: sample_rate={self.sample_rate}, rr_mean={rr_samples:.2f}, "
                        f"bpm_raw={self.last_bpm_raw:.2f}, hr_ema={self.last_bpm_ema:.2f}, bpm_out={bpm:.2f}"
                    )
                except Exception:
                    pass

            return bpm
        except Exception as e:
            print(f"Error calculating HR: {e}")
        
        return None

    def _estimate_hr_from_spectrum(self) -> Optional[float]:
        """
        基于频域主峰估计心率（BPM）。

        使用最近一段信号估计主频，用于对峰值法结果做一致性校验。
        """
        if len(self.signal_buffer) < 256:
            return None

        try:
            signal_arr = np.array(list(self.signal_buffer)[-512:], dtype=float)
            centered = signal_arr - np.mean(signal_arr)
            window = np.hanning(len(centered))
            spectrum = np.fft.rfft(centered * window)
            freqs = np.fft.rfftfreq(len(centered), d=1.0 / self.sample_rate)

            # 心率主频范围：0.7~3.0Hz (42~180 BPM)
            band = (freqs >= 0.7) & (freqs <= 3.0)
            if not np.any(band):
                return None

            power = np.abs(spectrum[band]) ** 2
            band_freqs = freqs[band]
            peak_idx = int(np.argmax(power))
            peak_hz = float(band_freqs[peak_idx])
            return float(np.clip(peak_hz * 60.0, 40.0, 180.0))
        except Exception:
            return None
    
    def calculate_snr(self) -> Optional[float]:
        """
        计算信噪比（Signal-to-Noise Ratio）
        
        SNR = Signal Power / Noise Power（dB）
        信号功率：采样点的均方值
        噪声功率：一阶差分（高频成分）的均方值
        
        Returns:
            SNR值（dB），如果数据不足返回None
        """
        if len(self.signal_buffer) < 100:
            return None
        
        try:
            signal_arr = np.array(list(self.signal_buffer), dtype=float)

            # 频域功率法：心率主频段作为信号，其余高频段作为噪声
            centered = signal_arr - np.mean(signal_arr)
            n = len(centered)
            window = np.hanning(n)
            spectrum = np.fft.rfft(centered * window)
            freqs = np.fft.rfftfreq(n, d=1.0 / self.sample_rate)
            power = np.abs(spectrum) ** 2

            signal_band = (freqs >= 0.7) & (freqs <= 3.5)
            noise_band = (freqs >= 5.0) & (freqs <= min(20.0, self.sample_rate / 2 - 0.1))

            signal_power = float(np.sum(power[signal_band])) if np.any(signal_band) else 0.0
            noise_power = float(np.sum(power[noise_band])) if np.any(noise_band) else 0.0

            # 避免数值不稳定
            signal_power = max(signal_power, 1e-8)
            noise_power = max(noise_power, 1e-8)

            snr_db = 10 * np.log10(signal_power / noise_power)
            snr_db = np.clip(snr_db, -10, 40)
            
            return float(snr_db)
        except Exception as e:
            print(f"Error calculating SNR: {e}")
        
        return None
    
    def calculate_hrv_metrics(self) -> Optional[Tuple[float, float]]:
        """
        计算心率变异性指标
        
        RMSSD: Root Mean Square of Successive RR Interval Differences
        pNN50: Percentage of successive RR intervals that differ by more than 50ms
        
        Returns:
            (rmssd, pnn50) 元组，如果数据不足返回None
        """
        if len(self.rr_intervals) < 3:
            return None
        
        try:
            intervals = np.array(list(self.rr_intervals))
            
            # 计算RR间隔的时间（毫秒）
            # 这里假设每个"1"代表一个峰值，需要根据实际采样率转换
            rr_ms = (intervals / self.sample_rate) * 1000
            
            # RMSSD：相邻RR间隔差的均方根
            rr_diff = np.diff(rr_ms)
            rmssd = np.sqrt(np.mean(rr_diff ** 2))
            
            # pNN50：差>50ms的比例
            pnn50 = np.sum(np.abs(rr_diff) > 50) / len(rr_diff) if len(rr_diff) > 0 else 0.0
            
            return float(rmssd), float(pnn50)
        except Exception as e:
            print(f"Error calculating HRV: {e}")
        
        return None
    
    def compute_fft_spectrum(self) -> Optional[Dict]:
        """
        计算FFT频谱
        
        提取频率域特征，用于显示频谱图和主峰定位
        
        Returns:
            包含 frequencies 和 magnitude 的字典，如果数据不足返回None
        """
        if len(self.signal_buffer) < 1024:
            return None
        
        try:
            # 取最新1024个采样点
            signal_slice = np.array(list(self.signal_buffer)[-1024:])
            
            # 应用汉宁窗以减少频谱泄露
            window = np.hanning(len(signal_slice))
            windowed_signal = signal_slice * window
            
            # 计算FFT
            fft_result = np.fft.fft(windowed_signal)
            frequencies = np.fft.fftfreq(len(windowed_signal), 1 / self.sample_rate)
            
            # 计算幅度谱
            magnitude = np.abs(fft_result)
            
            # 只取正频率部分
            positive_freq_idx = frequencies > 0
            frequencies_positive = frequencies[positive_freq_idx]
            magnitude_positive = magnitude[positive_freq_idx]
            
            # 只关注心率相关频率（0.5-5 Hz，对应 30-300 BPM）
            hr_range_mask = (frequencies_positive >= 0.5) & (frequencies_positive <= 5)
            
            return {
                'frequencies': frequencies_positive[hr_range_mask].tolist(),
                'magnitude': magnitude_positive[hr_range_mask].tolist()
            }
        except Exception as e:
            print(f"Error computing FFT: {e}")
        
        return None
    
    def should_compute_hrv(self) -> bool:
        """检查是否到达HRV计算时间间隔"""
        return self.hrv_sample_counter >= self.hrv_compute_interval
    
    def reset_hrv_counter(self) -> None:
        """重置HRV计数器"""
        self.hrv_sample_counter = 0
    
    def should_compute_fft(self) -> bool:
        """检查是否到达FFT计算时间间隔"""
        return self.fft_sample_counter >= self.fft_compute_interval
    
    def reset_fft_counter(self) -> None:
        """重置FFT计数器"""
        self.fft_sample_counter = 0
    
    def get_buffer_status(self) -> Dict:
        """
        获取缓冲区状态（用于调试）
        
        Returns:
            包含各缓冲区大小和统计的字典
        """
        return {
            'signal_buffer_size': len(self.signal_buffer),
            'rr_intervals_count': len(self.rr_intervals),
            'noise_buffer_size': len(self.noise_buffer),
            'hrv_counter': self.hrv_sample_counter,
            'fft_counter': self.fft_sample_counter
        }
