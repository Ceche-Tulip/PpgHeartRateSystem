"""
Mock PPG Signal Simulator
Generates realistic photoplethysmography (PPG) signals and transmits to backend.

PPG Signal Components:
  - AC component (1~3 Hz): Heart rate signal, default 75 BPM
  - DC baseline drift (0.2 Hz): Respiration-induced changes
  - Gaussian white noise
  - Sampling rate: 50 Hz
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

# Configuration
SAMPLE_RATE = 50  # Hz
SAMPLES_PER_SECOND = 50  # points per transmission
SEND_INTERVAL = 1.0  # seconds

# PPG signal parameters
HEART_RATE = 75  # BPM, default target
HEART_RATE_HZ = HEART_RATE / 60.0  # Convert to Hz (1.25 Hz)
RESPIRATION_FREQ = 0.2  # Hz, baseline drift frequency

# Noise parameters
NOISE_STD = 0.02  # Standard deviation of Gaussian noise

# Backend endpoint
BACKEND_URL = "http://localhost:8000/api/device/push"
TARGET_USER_ID = 1

# Request timeout
REQUEST_TIMEOUT = 2.0


class PPGSimulator:
    """Mock PPG signal generator."""
    
    def __init__(self, sample_rate=SAMPLE_RATE, user_id=TARGET_USER_ID):
        """
        Initialize simulator.
        
        Args:
            sample_rate (int): Sampling frequency in Hz.
            user_id (int): Target user ID for the signal.
        """
        self.sample_rate = sample_rate
        self.user_id = user_id
        self.time_elapsed = 0.0  # Elapsed time in seconds
        self.base_time_ms = int(datetime.now().timestamp() * 1000)  # Initial timestamp in ms
        
    def generate_signal(self, duration):
        """
        Generate PPG signal.
        
        Args:
            duration (float): Duration in seconds.
            
        Returns:
            np.ndarray: Generated PPG signal (1D array).
        """
        # Time vector
        num_samples = int(duration * self.sample_rate)
        t = np.linspace(0, duration, num_samples, endpoint=False)
        t_global = self.time_elapsed + t  # Global time for consistent oscillations
        
        # AC component: heart rate (primary) + higher harmonics
        ac_component = (
            0.5 * np.sin(2 * np.pi * HEART_RATE_HZ * t_global) +
            0.2 * np.sin(2 * np.pi * 2 * HEART_RATE_HZ * t_global)
        )
        
        # DC component: baseline + respiration-induced drift
        dc_component = 100 + 10 * np.sin(2 * np.pi * RESPIRATION_FREQ * t_global)
        
        # Gaussian white noise
        noise = np.random.normal(0, NOISE_STD, num_samples)
        
        # Combined signal
        signal = dc_component + ac_component + noise
        
        # Update elapsed time
        self.time_elapsed += duration
        
        return signal
    
    def get_timestamp_ms(self, index):
        """Get timestamp in milliseconds for a sample."""
        # Calculate the offset from the start of this batch
        # The data is sent in batches of SAMPLES_PER_SECOND (50 points = 1 second)
        # So the first point in the current batch should have a timestamp relative to now
        return int(datetime.now().timestamp() * 1000)


def send_data(signal_data, user_id, timestamp_ms):
    """
    Send signal data to backend via POST request.
    
    Args:
        signal_data (list or np.ndarray): The signal samples.
        user_id (int): Target user ID.
        timestamp_ms (int): Timestamp in milliseconds.
        
    Returns:
        bool: True if successful, False otherwise.
    """
    payload = {
        "target_user_id": user_id,
        "timestamp": timestamp_ms,
        "data": signal_data.tolist() if isinstance(signal_data, np.ndarray) else signal_data
    }
    
    try:
        response = requests.post(BACKEND_URL, json=payload, timeout=REQUEST_TIMEOUT)
        response.raise_for_status()
        logger.debug(f"Successfully sent {len(signal_data)} samples to {BACKEND_URL}")
        return True
    except requests.exceptions.ConnectionError:
        logger.error(f"Connection error: Could not connect to {BACKEND_URL}. "
                    f"Is the backend running?")
        return False
    except requests.exceptions.Timeout:
        logger.error(f"Timeout: Request to {BACKEND_URL} timed out after {REQUEST_TIMEOUT}s")
        return False
    except requests.exceptions.RequestException as e:
        logger.error(f"Request error: {e}")
        return False
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        return False


def main():
    """Main simulator loop."""
    logger.info("=" * 60)
    logger.info("PPG Signal Simulator")
    logger.info(f"Target Backend: {BACKEND_URL}")
    logger.info(f"Target User ID: {TARGET_USER_ID}")
    logger.info(f"Sample Rate: {SAMPLE_RATE} Hz")
    logger.info(f"Heart Rate: {HEART_RATE} BPM ({HEART_RATE_HZ:.2f} Hz)")
    logger.info(f"Transmission Interval: {SEND_INTERVAL} s ({SAMPLES_PER_SECOND} samples/batch)")
    logger.info("=" * 60)
    
    simulator = PPGSimulator(sample_rate=SAMPLE_RATE, user_id=TARGET_USER_ID)
    
    try:
        iteration = 0
        while True:
            iteration += 1
            
            # Generate signal for 1 second (50 samples)
            signal = simulator.generate_signal(SEND_INTERVAL)
            
            # Get current timestamp in milliseconds
            timestamp_ms = simulator.get_timestamp_ms(0)
            
            # Send to backend
            success = send_data(signal, TARGET_USER_ID, timestamp_ms)
            
            if success:
                logger.info(f"[Batch {iteration}] Sent {len(signal)} samples at {timestamp_ms} ms")
            else:
                logger.warning(f"[Batch {iteration}] Failed to send, will retry...")
            
            # Wait before next transmission
            time.sleep(SEND_INTERVAL)
    
    except KeyboardInterrupt:
        logger.info("\nSimulator stopped by user.")
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        raise


if __name__ == "__main__":
    main()
