# Vision-Based 6-DOF Robotic Arm for Automated Defect Detection & Sorting

## Overview
An Edge-to-Cloud industrial quality inspection system built on a **Raspberry Pi 4 (Linux)** that integrates a **6-DOF articulated robotic arm** with cloud-hosted **Vision-Language Model (VLM)** inference via the **OpenRouter HTTPS REST API**.

## Architecture Flow
`[50 MP Camera] ──► [Raspberry Pi 4 (Linux / OpenCV)] ──(HTTPS POST / Base64)──► [Cloud VLM API]`
`                                                                                    │`
`[6-DOF Robotic Arm] ◄──(I2C / PWM via PCA9685)── [JSON Verdict Parser] ◄───────────┘`

## Key Results & Features
* **90% Defect Detection Accuracy** & **100% Material Classification Accuracy** (Bearings & Elbow Pipes).
* **Edge-to-Cloud Architecture:** Offloads heavy GPU vision inference to cloud servers via structured JSON REST API calls while maintaining real-time hardware servo actuation on Linux.
* **Smooth Trajectory Control:** Step-interpolated PWM control across 6 servo channels (`PCA9685`) to sort parts into Approved or Reject bins without mechanical shock.
