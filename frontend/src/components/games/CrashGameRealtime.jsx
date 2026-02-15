import React, { useState, useEffect, useRef, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { toast } from 'sonner';
import { useAuth } from '../../App';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const WS_URL = BACKEND_URL.replace('https://', 'wss://').replace('http://', 'ws://');

const CrashGameRealtime = () => {
  const { user, updateBalance } = useAuth();
  const navigate = useNavigate();
  
  // Game state
  const [phase, setPhase] = useState('waiting');
  const [multiplier, setMultiplier] = useState(1.0);
  const [countdown, setCountdown] = useState(10);
  const [roundId, setRoundId] = useState(null);
  const [serverSeedHash, setServerSeedHash] = useState('');
  
  // Bets
  const [bets, setBets] = useState([]);
  const [cashouts, setCashouts] = useState([]);
  const [myBet, setMyBet] = useState(null);
  const [myCashout, setMyCashout] = useState(null);
  
  // History
  const [history, setHistory] = useState([]);
  
  // Controls
  const [betAmount, setBetAmount] = useState(10);
  const [autoCashout, setAutoCashout] = useState(null);
  const [loading, setLoading] = useState(false);
  
  // WebSocket
  const wsRef = useRef(null);
  const reconnectTimeoutRef = useRef(null);
  
  // Canvas animation
  const canvasRef = useRef(null);
  const animationRef = useRef(null);
  
  // Connect to WebSocket
  const connectWebSocket = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) return;
    
    try {
      wsRef.current = new WebSocket(`${WS_URL}/api/crash/ws`);
      
      wsRef.current.onopen = () => {
        console.log('Crash WebSocket connected');
        // Authenticate if user is logged in
        if (user?.id) {
          wsRef.current.send(JSON.stringify({ type: 'auth', user_id: user.id }));
        }
      };
      
      wsRef.current.onmessage = (event) => {
        const data = JSON.parse(event.data);
        handleWebSocketMessage(data);
      };
      
      wsRef.current.onclose = () => {
        console.log('Crash WebSocket disconnected');
        // Reconnect after 3 seconds
        reconnectTimeoutRef.current = setTimeout(connectWebSocket, 3000);
      };
      
      wsRef.current.onerror = (error) => {
        console.error('WebSocket error:', error);
      };
    } catch (error) {
      console.error('Failed to connect WebSocket:', error);
      reconnectTimeoutRef.current = setTimeout(connectWebSocket, 3000);
    }
  }, [user]);
  
  // Handle WebSocket messages
  const handleWebSocketMessage = (data) => {
    switch (data.type) {
      case 'init':
        setRoundId(data.round_id);
        setPhase(data.phase);
        setMultiplier(data.multiplier || 1.0);
        setServerSeedHash(data.server_seed_hash);
        setBets(data.bets || []);
        setHistory(data.history || []);
        break;
        
      case 'phase_change':
        setPhase(data.phase);
        setRoundId(data.round_id);
        if (data.server_seed_hash) setServerSeedHash(data.server_seed_hash);
        if (data.phase === 'waiting' || data.phase === 'betting') {
          setMultiplier(1.0);
          setCashouts([]);
          setMyBet(null);
          setMyCashout(null);
        }
        if (data.bets) setBets(data.bets);
        if (data.betting_time) setCountdown(data.betting_time);
        break;
        
      case 'betting_countdown':
        setCountdown(data.seconds);
        break;
        
      case 'multiplier_update':
        setMultiplier(data.multiplier);
        if (data.cashouts) setCashouts(data.cashouts);
        break;
        
      case 'new_bet':
        setBets(prev => [...prev, {
          user_id: data.user_id,
          username: data.username,
          bet: data.bet
        }]);
        break;
        
      case 'player_cashout':
        setCashouts(prev => [...prev, {
          user_id: data.user_id,
          username: data.username,
          multiplier: data.multiplier,
          win: data.win
        }]);
        break;
        
      case 'auto_cashout':
        if (data.user_id === user?.id) {
          setMyCashout({
            multiplier: data.multiplier,
            win: data.win
          });
          toast.success(`Auto cashout: +${data.win.toFixed(2)}₽ (x${data.multiplier})`);
          refreshBalance();
        }
        break;
        
      case 'crashed':
        setPhase('crashed');
        setMultiplier(data.crash_point);
        if (data.winners) setCashouts(data.winners);
        // Update history
        setHistory(prev => [{
          round_id: data.round_id,
          crash_point: data.crash_point,
          server_seed: data.server_seed
        }, ...prev].slice(0, 20));
        // Check if we lost
        if (myBet && !myCashout) {
          toast.error(`Crash at x${data.crash_point}! You lost ${myBet.bet}₽`);
        }
        break;
        
      case 'ping':
        wsRef.current?.send(JSON.stringify({ type: 'pong' }));
        break;
    }
  };
  
  // Refresh user balance
  const refreshBalance = async () => {
    try {
      const token = localStorage.getItem('token');
      const res = await fetch(`${BACKEND_URL}/api/auth/me`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      const data = await res.json();
      if (data.success) {
        updateBalance(data.user.balance);
      }
    } catch (e) {}
  };
  
  // Place bet
  const placeBet = async () => {
    if (!user) return navigate('/login');
    if (user.balance < betAmount) return toast.error('Insufficient balance');
    if (phase !== 'betting') return toast.error('Bets not accepted');
    if (myBet) return toast.error('Already placed bet');
    
    setLoading(true);
    try {
      const token = localStorage.getItem('token');
      const res = await fetch(`${BACKEND_URL}/api/crash/bet`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify({
          bet: betAmount,
          auto_cashout: autoCashout
        })
      });
      
      const data = await res.json();
      if (data.success) {
        setMyBet({
          bet: betAmount,
          auto_cashout: autoCashout
        });
        updateBalance(data.balance);
        toast.success('Bet placed!');
      } else {
        toast.error(data.detail || 'Failed to place bet');
      }
    } catch (e) {
      toast.error('Connection error');
    }
    setLoading(false);
  };
  
  // Cashout
  const cashout = async () => {
    if (!myBet || myCashout || phase !== 'running') return;
    
    setLoading(true);
    try {
      const token = localStorage.getItem('token');
      const res = await fetch(`${BACKEND_URL}/api/crash/cashout`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        }
      });
      
      const data = await res.json();
      if (data.success) {
        setMyCashout({
          multiplier: data.multiplier,
          win: data.win
        });
        updateBalance(data.balance);
        toast.success(`Cashed out: +${data.win.toFixed(2)}₽ (x${data.multiplier})`);
      } else {
        toast.error(data.detail || 'Failed to cashout');
      }
    } catch (e) {
      toast.error('Connection error');
    }
    setLoading(false);
  };
  
  // Canvas animation for rocket
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    
    const ctx = canvas.getContext('2d');
    const width = canvas.width;
    const height = canvas.height;
    
    const drawRocket = () => {
      ctx.clearRect(0, 0, width, height);
      
      // Background gradient
      const bgGradient = ctx.createLinearGradient(0, 0, 0, height);
      bgGradient.addColorStop(0, '#0f0f1a');
      bgGradient.addColorStop(1, '#1a1a2e');
      ctx.fillStyle = bgGradient;
      ctx.fillRect(0, 0, width, height);
      
      // Draw stars
      ctx.fillStyle = '#ffffff';
      for (let i = 0; i < 50; i++) {
        const x = (i * 137) % width;
        const y = (i * 97) % height;
        const size = (i % 3) + 1;
        ctx.beginPath();
        ctx.arc(x, y, size, 0, Math.PI * 2);
        ctx.fill();
      }
      
      if (phase === 'running' || phase === 'crashed') {
        // Calculate rocket position based on multiplier
        const progress = Math.min((multiplier - 1) / 10, 1);
        const rocketX = 50 + progress * (width - 100);
        const rocketY = height - 50 - progress * (height - 100);
        
        // Draw trail
        const gradient = ctx.createLinearGradient(50, height - 50, rocketX, rocketY);
        gradient.addColorStop(0, 'rgba(251, 191, 36, 0)');
        gradient.addColorStop(1, 'rgba(251, 191, 36, 0.8)');
        
        ctx.beginPath();
        ctx.moveTo(50, height - 50);
        ctx.quadraticCurveTo(rocketX / 2, rocketY, rocketX, rocketY);
        ctx.strokeStyle = gradient;
        ctx.lineWidth = 4;
        ctx.stroke();
        
        // Draw rocket
        ctx.save();
        ctx.translate(rocketX, rocketY);
        ctx.rotate(-Math.PI / 4 - progress * 0.3);
        
        if (phase === 'crashed') {
          // Explosion
          ctx.fillStyle = '#ef4444';
          ctx.beginPath();
          ctx.arc(0, 0, 30, 0, Math.PI * 2);
          ctx.fill();
          
          ctx.fillStyle = '#fbbf24';
          ctx.beginPath();
          ctx.arc(0, 0, 20, 0, Math.PI * 2);
          ctx.fill();
        } else {
          // Rocket body
          ctx.fillStyle = '#fbbf24';
          ctx.beginPath();
          ctx.moveTo(0, -15);
          ctx.lineTo(10, 15);
          ctx.lineTo(-10, 15);
          ctx.closePath();
          ctx.fill();
          
          // Rocket flame
          ctx.fillStyle = '#ef4444';
          ctx.beginPath();
          ctx.moveTo(-5, 15);
          ctx.lineTo(0, 30);
          ctx.lineTo(5, 15);
          ctx.closePath();
          ctx.fill();
        }
        
        ctx.restore();
      }
      
      animationRef.current = requestAnimationFrame(drawRocket);
    };
    
    drawRocket();
    
    return () => {
      if (animationRef.current) {
        cancelAnimationFrame(animationRef.current);
      }
    };
  }, [phase, multiplier]);
  
  // Connect WebSocket on mount
  useEffect(() => {
    connectWebSocket();
    
    return () => {
      if (reconnectTimeoutRef.current) {
        clearTimeout(reconnectTimeoutRef.current);
      }
      if (wsRef.current) {
        wsRef.current.close();
      }
    };
  }, [connectWebSocket]);
  
  // Get phase display text
  const getPhaseText = () => {
    switch (phase) {
      case 'waiting': return 'Preparing...';
      case 'betting': return `Place bets: ${countdown}s`;
      case 'running': return 'Flying!';
      case 'crashed': return 'CRASHED!';
      default: return 'Connecting...';
    }
  };
  
  return (
    <div className="crash-realtime-container" data-testid="crash-realtime">
      {/* History Bar */}
      <div className="crash-history-bar">
        <div className="history-label">
          <i className="fa-solid fa-clock-rotate-left"></i>
          <span>History</span>
        </div>
        <div className="history-items">
          {history.slice(0, 15).map((h, i) => (
            <div 
              key={h.round_id || i} 
              className={`history-chip ${h.crash_point < 2 ? 'red' : h.crash_point >= 10 ? 'gold' : 'green'}`}
            >
              {h.crash_point?.toFixed(2)}x
            </div>
          ))}
        </div>
      </div>
      
      {/* Main Game Area */}
      <div className="crash-main">
        {/* Canvas Display */}
        <div className="crash-display">
          <canvas ref={canvasRef} width={600} height={400} className="crash-canvas" />
          
          <div className={`crash-overlay ${phase}`}>
            <div className="multiplier-display">
              {phase === 'betting' ? (
                <>
                  <div className="phase-icon betting">
                    <i className="fa-solid fa-hand-holding-dollar"></i>
                  </div>
                  <div className="countdown-big">{countdown}</div>
                  <div className="phase-text">Place your bets!</div>
                </>
              ) : phase === 'waiting' ? (
                <>
                  <div className="phase-icon waiting">
                    <i className="fa-solid fa-hourglass-half"></i>
                  </div>
                  <div className="phase-text">Next round starting...</div>
                </>
              ) : (
                <>
                  <div className={`multiplier-value ${phase === 'crashed' ? 'crashed' : ''}`}>
                    {multiplier.toFixed(2)}x
                  </div>
                  {phase === 'crashed' && (
                    <div className="crashed-text">
                      <i className="fa-solid fa-explosion"></i> CRASHED!
                    </div>
                  )}
                </>
              )}
            </div>
          </div>
        </div>
        
        {/* Controls */}
        <div className="crash-controls">
          <div className="control-section">
            <label>Bet Amount</label>
            <div className="bet-input-group">
              <button onClick={() => setBetAmount(Math.max(1, betAmount / 2))} disabled={phase !== 'betting' || myBet}>½</button>
              <input 
                type="number" 
                value={betAmount}
                onChange={(e) => setBetAmount(Math.max(1, parseFloat(e.target.value) || 1))}
                disabled={phase !== 'betting' || myBet}
              />
              <span className="currency">₽</span>
              <button onClick={() => setBetAmount(Math.min(user?.balance || 10000, betAmount * 2))} disabled={phase !== 'betting' || myBet}>×2</button>
            </div>
          </div>
          
          <div className="control-section">
            <label>Auto Cashout (optional)</label>
            <div className="auto-cashout-group">
              <input 
                type="number" 
                step="0.1"
                placeholder="e.g. 2.0"
                value={autoCashout || ''}
                onChange={(e) => setAutoCashout(e.target.value ? parseFloat(e.target.value) : null)}
                disabled={phase !== 'betting' || myBet}
              />
              <span className="currency">x</span>
            </div>
          </div>
          
          {/* My bet info */}
          {myBet && (
            <div className="my-bet-info">
              <div className="bet-amount">
                <i className="fa-solid fa-coins"></i>
                Bet: {myBet.bet}₽
              </div>
              {myCashout ? (
                <div className="cashout-result win">
                  <i className="fa-solid fa-trophy"></i>
                  Won: {myCashout.win.toFixed(2)}₽ at x{myCashout.multiplier}
                </div>
              ) : phase === 'running' ? (
                <div className="potential-win">
                  Potential: {(myBet.bet * multiplier).toFixed(2)}₽
                </div>
              ) : phase === 'crashed' ? (
                <div className="cashout-result lose">
                  <i className="fa-solid fa-xmark"></i>
                  Lost: {myBet.bet}₽
                </div>
              ) : null}
            </div>
          )}
          
          {/* Action Button */}
          {phase === 'betting' && !myBet ? (
            <button 
              className="action-btn bet"
              onClick={placeBet}
              disabled={loading || !user}
              data-testid="crash-bet-btn"
            >
              {loading ? (
                <><i className="fa-solid fa-spinner fa-spin"></i> Processing...</>
              ) : (
                <><i className="fa-solid fa-play"></i> Place Bet {betAmount}₽</>
              )}
            </button>
          ) : phase === 'running' && myBet && !myCashout ? (
            <button 
              className="action-btn cashout"
              onClick={cashout}
              disabled={loading}
              data-testid="crash-cashout-btn"
            >
              <i className="fa-solid fa-hand-holding-dollar"></i>
              Cashout {(myBet.bet * multiplier).toFixed(2)}₽
            </button>
          ) : (
            <button className="action-btn waiting" disabled>
              {phase === 'waiting' ? 'Waiting...' : 
               phase === 'betting' && myBet ? 'Bet Placed!' :
               myCashout ? 'Cashed Out!' :
               phase === 'crashed' ? 'Next Round...' : 'Game in progress...'}
            </button>
          )}
        </div>
      </div>
      
      {/* Players Panel */}
      <div className="crash-players">
        <h3><i className="fa-solid fa-users"></i> Players ({bets.length})</h3>
        <div className="players-list">
          {bets.map((bet, i) => {
            const cashoutData = cashouts.find(c => c.user_id === bet.user_id);
            return (
              <div key={bet.user_id || i} className={`player-row ${cashoutData ? 'cashed' : ''}`}>
                <div className="player-info">
                  <span className="player-name">{bet.username || 'Player'}</span>
                  <span className="player-bet">{bet.bet}₽</span>
                </div>
                {cashoutData ? (
                  <div className="player-cashout">
                    <span className="cashout-mult">x{cashoutData.multiplier}</span>
                    <span className="cashout-win">+{cashoutData.win.toFixed(0)}₽</span>
                  </div>
                ) : phase === 'crashed' ? (
                  <div className="player-lost">
                    <i className="fa-solid fa-xmark"></i>
                  </div>
                ) : null}
              </div>
            );
          })}
        </div>
      </div>
      
      {/* Provably Fair Info */}
      <div className="crash-fair-info">
        <i className="fa-solid fa-shield-check"></i>
        <span>Server Seed Hash: {serverSeedHash?.slice(0, 16)}...</span>
      </div>
    </div>
  );
};

export default CrashGameRealtime;
