

# TCP Congestion Control Algorithms
main source: https://vt200.com/tcp-congestion-cubic-quic-bbr/


## Terminology 

CWND (Congestion Window) - size of window that sender can send without receiving ACKs. It is used to control the amount of data which can be sent before receiving an acknowledgment from the receiver. CWND is a crucial component of TCP's congestion control mechanism, as it helps to prevent network congestion by limitting the amount of data in transit.

ssthresh (Slow Start Threshold) - threshold which determines the transition between the slow start and congestion avoidance phases in TCP congestion control. When the congestion window (CWND) exceeds the ssthresh, TCP transitions from the slow start phase to the congestion avoidance phase, where it increases the CWND more conservatively to avoid network congestion.

RTT (Round Trip Time) - time it takes for a packet to travel from the sender to the receiver and back again.

Slow start - TCP starts with a small congestion window (CWND) and increases it exponentially with each acknowledgment received until it reaches the slow start threshold (ssthresh). 

Congestion avoidance - Once the CWND exceeds the ssthresh, TCP enters the congestion avoidance phase, where it increases the CWND more conservatively (linearly) to avoid network congestion.

Fast retransmit - when TCP detects a packet loss (usually through the reception of duplicate ACKs), it immediately retransmits the lost packet without waiting for a timeout.

Fast recovery - after a fast retransmit, TCP enters the fast recovery phase, where it temporarily reduces the CWND and ssthresh to prevent further congestion, but allows for continued data transmission without waiting for a timeout.

## TCP Reno

TCP Reno is a congestion control algorithm, it uses a combination of 
1. slow start,
2. congestion avoidance,
3. fast retransmit, and
4. fast recovery.


![alt text](image.png)

## TCP Tahoe

TCP Tahoe is an earlier congestion control algorithm, which uses
1. slow start,
2. congestion avoidance, and
3. fast retransmit. 

However, it does not implement fast recovery. When TCP Tahoe detects a packet loss (usually through the reception of duplicate ACKs), it immediately retransmits the lost packet and resets the congestion window (CWND) to one segment, starting at slow start again.



![alt text](image-1.png)

source: https://www.google.com/url?sa=t&source=web&rct=j&url=https%3A%2F%2Fwww.geeksforgeeks.org%2Ftcp-tahoe-and-tcp-reno%2F&ved=0CBkQjhxqFwoTCMj11q_G8pMDFQAAAAAdAAAAABAK&opi=89978449


## Cubic 


Cubic is a newer congestion control algorithm that is designed to perform well in high-bandwidth, high-latency networks.
It uses
1. a cubic function to determine the congestion window (CWND) size, which allows it to increase the CWND more aggressively than TCP Reno in high-bandwidth networks, while still being responsive to network congestion.
2. It also incorporates a mechanism called "TCP-friendly" behavior, which allows it to coexist with other TCP flows without causing excessive congestion. 

W = C(t-K)^3 + Wmax

Where:
- W is the congestion window size at time t.
- C is a scaling factor that determines how quickly the congestion window grows.
- t is the time since the last congestion event (e.g., packet loss).
- K is the time at which the congestion window reaches its maximum size (Wmax) after a congestion event.
- Wmax is the maximum congestion window size reached before the last congestion event.

TODO: CWND


![alt text](image-2.png)
TODO: same source
## BBR

BBR (Bottleneck Bandwidth and Round-trip propagation time) is a congestion control algorithm, which does not rely on packet loss as a signal of congestion.
Instead, it estimates the bottleneck bandwidth and round-trip time (RTT) of the network path to determine the optimal congestion window (CWND) size.

BBR operates in four phases:
1. Startup: BBR starts with a small congestion window and rapidly increases it to quickly probe the available bandwidth.
2. Drain: Once BBR detects that it has reached the bottleneck bandwidth, it enters the drain phase, where it reduces the congestion window to drain any queues that may have formed in the network.
3. Probe Bandwidth: After draining, BBR enters the probe bandwidth phase, where it periodically increases the congestion window to probe for additional bandwidth while monitoring the round-trip time to ensure it does not cause excessive congestion.
4. Probe RTT: BBR periodically enters the probe RTT phase, where it reduces the congestion window to a small value to measure the minimum round-trip time (RTT) of the network path, which helps it to adjust its congestion window more accurately.


## QUIC 

continue:



# Topology of our network



