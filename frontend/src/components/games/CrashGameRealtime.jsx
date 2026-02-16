import React, { useState, useEffect, useRef, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { toast } from 'sonner';
import { useAuth } from '../../App';
import './crash-game.css';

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
  const [autoCashoutEnabled, setAutoCashoutEnabled] = useState(false);
  const [loading, setLoading] = useState(false);
  
  // WebSocket
  const wsRef = useRef(null);
  const reconnectTimeoutRef = useRef(null);
  
  // Canvas animation
  const canvasRef = useRef(null);
  const animationRef = useRef(null);
  const multiplierRef = useRef(1.0);
  const phaseRef = useRef('waiting');
  
  // Update refs when state changes
  useEffect(() => {
    multiplierRef.current = multiplier;
  }, [multiplier]);
  
  useEffect(() => {
    phaseRef.current = phase;
  }, [phase]);
  
  // Connect to WebSocket
  const connectWebSocket = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) return;
    
    try {
      wsRef.current = new WebSocket(`${WS_URL}/api/crash/ws`);
      
      wsRef.current.onopen = () => {
        console.log('Crash WebSocket connected');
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
          toast.success(`Авто-вывод: +${data.win.toFixed(2)}₽ (x${data.multiplier})`);
          refreshBalance();
        }
        break;
        
      case 'crashed':
        setPhase('crashed');
        setMultiplier(data.crash_point);
        if (data.winners) setCashouts(data.winners);
        setHistory(prev => [{
          round_id: data.round_id,
          crash_point: data.crash_point,
          server_seed: data.server_seed
        }, ...prev].slice(0, 20));
        if (myBet && !myCashout) {
          toast.error(`Крах на x${data.crash_point}! Потеряно ${myBet.bet}₽`);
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
    if (user.balance < betAmount) return toast.error('Недостаточно средств');
    if (phase !== 'betting') return toast.error('Ставки не принимаются');
    if (myBet) return toast.error('Ставка уже сделана');
    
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
          auto_cashout: autoCashoutEnabled ? autoCashout : null
        })
      });
      
      const data = await res.json();
      if (data.success) {
        setMyBet({
          bet: betAmount,
          auto_cashout: autoCashoutEnabled ? autoCashout : null
        });
        updateBalance(data.balance);
        toast.success('Ставка принята!');
      } else {
        toast.error(data.detail || 'Ошибка ставки');
      }
    } catch (e) {
      toast.error('Ошибка соединения');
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
        toast.success(`Выведено: +${data.win.toFixed(2)}₽ (x${data.multiplier})`);
      } else {
        toast.error(data.detail || 'Ошибка вывода');
      }
    } catch (e) {
      toast.error('Ошибка соединения');
    }
    setLoading(false);
  };
  
  // Canvas animation for rocket
  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    
    const ctx = canvas.getContext('2d');
    let width = canvas.width;
    let height = canvas.height;
    
    // Stars background
    const stars = [];
    for (let i = 0; i < 100; i++) {
      stars.push({
        x: Math.random() * 800,
        y: Math.random() * 500,
        size: Math.random() * 2 + 0.5,
        speed: Math.random() * 0.5 + 0.2,
        twinkle: Math.random() * Math.PI * 2
      });
    }
    
    // Trail points
    const trailPoints = [];
    
    const drawFrame = (timestamp) => {
      const currentMultiplier = multiplierRef.current;
      const currentPhase = phaseRef.current;
      
      ctx.clearRect(0, 0, width, height);
      
      // Draw cosmic background gradient
      const bgGradient = ctx.createLinearGradient(0, 0, 0, height);
      bgGradient.addColorStop(0, '#0a0a1a');
      bgGradient.addColorStop(0.5, '#121228');
      bgGradient.addColorStop(1, '#1a1a35');
      ctx.fillStyle = bgGradient;
      ctx.fillRect(0, 0, width, height);
      
      // Draw planet in background
      const planetGradient = ctx.createRadialGradient(width - 80, height - 60, 10, width - 80, height - 60, 50);
      planetGradient.addColorStop(0, '#3b5998');
      planetGradient.addColorStop(1, '#1a1a35');
      ctx.fillStyle = planetGradient;
      ctx.beginPath();
      ctx.arc(width - 80, height - 60, 45, 0, Math.PI * 2);
      ctx.fill();
      
      // Planet ring
      ctx.strokeStyle = 'rgba(100, 150, 255, 0.3)';
      ctx.lineWidth = 2;
      ctx.beginPath();
      ctx.ellipse(width - 80, height - 60, 65, 15, -0.3, 0, Math.PI * 2);
      ctx.stroke();
      
      // Draw twinkling stars
      stars.forEach((star, i) => {
        star.twinkle += 0.02;
        const alpha = 0.4 + Math.sin(star.twinkle) * 0.4;
        ctx.fillStyle = `rgba(255, 255, 255, ${alpha})`;
        ctx.beginPath();
        ctx.arc(star.x, star.y, star.size, 0, Math.PI * 2);
        ctx.fill();
      });
      
      // Draw ground/launch pad
      const groundGradient = ctx.createLinearGradient(0, height - 40, 0, height);
      groundGradient.addColorStop(0, '#1f2937');
      groundGradient.addColorStop(1, '#111827');
      ctx.fillStyle = groundGradient;
      ctx.fillRect(0, height - 40, width, 40);
      
      // Launch pad
      ctx.fillStyle = '#374151';
      ctx.fillRect(20, height - 50, 60, 10);
      
      // Draw grid lines
      ctx.strokeStyle = 'rgba(75, 85, 99, 0.2)';
      ctx.lineWidth = 1;
      for (let i = 0; i < 10; i++) {
        const y = height - 50 - (i * 40);
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(width, y);
        ctx.stroke();
      }
      
      if (currentPhase === 'running' || currentPhase === 'crashed') {
        // Calculate rocket position
        const progress = Math.min((currentMultiplier - 1) / 8, 1);
        const curveStrength = 0.6;
        
        const startX = 50;
        const startY = height - 60;
        const endX = width - 100;
        const endY = 50;
        
        // Curved path
        const t = progress;
        const controlX = startX + (endX - startX) * 0.3;
        const controlY = startY - (startY - endY) * curveStrength;
        
        const rocketX = (1-t)*(1-t)*startX + 2*(1-t)*t*controlX + t*t*endX;
        const rocketY = (1-t)*(1-t)*startY + 2*(1-t)*t*controlY + t*t*endY;
        
        // Add to trail
        if (currentPhase === 'running' && trailPoints.length < 100) {
          trailPoints.push({ x: rocketX, y: rocketY, alpha: 1 });
        }
        
        // Draw trail
        if (trailPoints.length > 1) {
          for (let i = 1; i < trailPoints.length; i++) {
            const alpha = (i / trailPoints.length) * 0.8;
            const gradient = ctx.createLinearGradient(
              trailPoints[i-1].x, trailPoints[i-1].y,
              trailPoints[i].x, trailPoints[i].y
            );
            gradient.addColorStop(0, `rgba(251, 191, 36, ${alpha * 0.3})`);
            gradient.addColorStop(1, `rgba(251, 191, 36, ${alpha * 0.8})`);
            
            ctx.beginPath();
            ctx.moveTo(trailPoints[i-1].x, trailPoints[i-1].y);
            ctx.lineTo(trailPoints[i].x, trailPoints[i].y);
            ctx.strokeStyle = gradient;
            ctx.lineWidth = 3 + (i / trailPoints.length) * 5;
            ctx.lineCap = 'round';
            ctx.stroke();
          }
        }
        
        // Draw rocket
        ctx.save();
        ctx.translate(rocketX, rocketY);
        
        // Calculate rocket angle based on trajectory
        const angle = Math.atan2(
          rocketY - (trailPoints[trailPoints.length - 2]?.y || startY),
          rocketX - (trailPoints[trailPoints.length - 2]?.x || startX)
        );
        ctx.rotate(angle - Math.PI / 2);
        
        if (currentPhase === 'crashed') {
          // Explosion effect
          const explosionTime = (timestamp % 1000) / 1000;
          
          // Outer explosion
          const outerGradient = ctx.createRadialGradient(0, 0, 0, 0, 0, 50);
          outerGradient.addColorStop(0, `rgba(255, 100, 50, ${0.8 - explosionTime * 0.5})`);
          outerGradient.addColorStop(0.5, `rgba(255, 50, 0, ${0.5 - explosionTime * 0.3})`);
          outerGradient.addColorStop(1, 'rgba(255, 0, 0, 0)');
          ctx.fillStyle = outerGradient;
          ctx.beginPath();
          ctx.arc(0, 0, 40 + explosionTime * 20, 0, Math.PI * 2);
          ctx.fill();
          
          // Inner explosion
          const innerGradient = ctx.createRadialGradient(0, 0, 0, 0, 0, 25);
          innerGradient.addColorStop(0, '#fff');
          innerGradient.addColorStop(0.3, '#fbbf24');
          innerGradient.addColorStop(1, '#ef4444');
          ctx.fillStyle = innerGradient;
          ctx.beginPath();
          ctx.arc(0, 0, 25, 0, Math.PI * 2);
          ctx.fill();
        } else {
          // Rocket body
          ctx.fillStyle = '#e5e7eb';
          ctx.beginPath();
          ctx.moveTo(0, -25);
          ctx.lineTo(12, 15);
          ctx.lineTo(8, 20);
          ctx.lineTo(-8, 20);
          ctx.lineTo(-12, 15);
          ctx.closePath();
          ctx.fill();
          
          // Rocket nose
          ctx.fillStyle = '#ef4444';
          ctx.beginPath();
          ctx.moveTo(0, -25);
          ctx.lineTo(6, -10);
          ctx.lineTo(-6, -10);
          ctx.closePath();
          ctx.fill();
          
          // Window
          ctx.fillStyle = '#3b82f6';
          ctx.beginPath();
          ctx.arc(0, 0, 5, 0, Math.PI * 2);
          ctx.fill();
          ctx.strokeStyle = '#1e40af';
          ctx.lineWidth = 1;
          ctx.stroke();
          
          // Fins
          ctx.fillStyle = '#ef4444';
          ctx.beginPath();
          ctx.moveTo(-8, 15);
          ctx.lineTo(-18, 25);
          ctx.lineTo(-8, 20);
          ctx.closePath();
          ctx.fill();
          
          ctx.beginPath();
          ctx.moveTo(8, 15);
          ctx.lineTo(18, 25);
          ctx.lineTo(8, 20);
          ctx.closePath();
          ctx.fill();
          
          // Flame
          const flameOffset = Math.sin(timestamp / 50) * 3;
          const flameGradient = ctx.createLinearGradient(0, 20, 0, 45 + flameOffset);
          flameGradient.addColorStop(0, '#fbbf24');
          flameGradient.addColorStop(0.5, '#f97316');
          flameGradient.addColorStop(1, '#ef4444');
          ctx.fillStyle = flameGradient;
          ctx.beginPath();
          ctx.moveTo(-6, 20);
          ctx.quadraticCurveTo(-8, 30, 0, 40 + flameOffset);
          ctx.quadraticCurveTo(8, 30, 6, 20);
          ctx.closePath();
          ctx.fill();
          
          // Inner flame
          ctx.fillStyle = '#fef3c7';
          ctx.beginPath();
          ctx.moveTo(-3, 20);
          ctx.quadraticCurveTo(-4, 28, 0, 32 + flameOffset / 2);
          ctx.quadraticCurveTo(4, 28, 3, 20);
          ctx.closePath();
          ctx.fill();
        }
        
        ctx.restore();
      } else {
        // Clear trail when not running
        trailPoints.length = 0;
        
        // Draw idle rocket on launch pad
        ctx.save();
        ctx.translate(50, height - 80);
        
        // Rocket body
        ctx.fillStyle = '#e5e7eb';
        ctx.beginPath();
        ctx.moveTo(0, -25);
        ctx.lineTo(12, 15);
        ctx.lineTo(8, 20);
        ctx.lineTo(-8, 20);
        ctx.lineTo(-12, 15);
        ctx.closePath();
        ctx.fill();
        
        // Rocket nose
        ctx.fillStyle = '#ef4444';
        ctx.beginPath();
        ctx.moveTo(0, -25);
        ctx.lineTo(6, -10);
        ctx.lineTo(-6, -10);
        ctx.closePath();
        ctx.fill();
        
        // Window
        ctx.fillStyle = '#3b82f6';
        ctx.beginPath();
        ctx.arc(0, 0, 5, 0, Math.PI * 2);
        ctx.fill();
        
        // Fins
        ctx.fillStyle = '#ef4444';
        ctx.beginPath();
        ctx.moveTo(-8, 15);
        ctx.lineTo(-18, 25);
        ctx.lineTo(-8, 20);
        ctx.closePath();
        ctx.fill();
        
        ctx.beginPath();
        ctx.moveTo(8, 15);
        ctx.lineTo(18, 25);
        ctx.lineTo(8, 20);
        ctx.closePath();
        ctx.fill();
        
        ctx.restore();
      }
      
      animationRef.current = requestAnimationFrame(drawFrame);
    };
    
    drawFrame(0);
    
    return () => {
      if (animationRef.current) {
        cancelAnimationFrame(animationRef.current);
      }
    };
  }, []);
  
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
  
  // Get history color
  const getHistoryColor = (point) => {
    if (point < 1.5) return '#ef4444';
    if (point < 2) return '#f97316';
    if (point < 5) return '#22c55e';
    return '#fbbf24';
  };
  
  return (
    <div className="crash-container" data-testid="crash-realtime">
      {/* History Bar */}
      <div className="crash-history">
        {history.slice(0, 12).map((h, i) => (
          <div 
            key={h.round_id || i}
            className="history-item"
            style={{ backgroundColor: getHistoryColor(h.crash_point) }}
          >
            x{h.crash_point?.toFixed(2)}
          </div>
        ))}
      </div>
      
      {/* Main Game Display */}
      <div className="crash-game-area">
        <canvas 
          ref={canvasRef} 
          width={600} 
          height={400} 
          className="crash-canvas" 
        />
        
        {/* Overlay */}
        <div className={`crash-overlay ${phase}`}>
          {phase === 'betting' ? (
            <div className="overlay-content betting">
              <div className="countdown-circle">
                <svg viewBox="0 0 100 100">
                  <circle 
                    cx="50" cy="50" r="45" 
                    fill="none" 
                    stroke="rgba(34, 197, 94, 0.2)" 
                    strokeWidth="6"
                  />
                  <circle 
                    cx="50" cy="50" r="45" 
                    fill="none" 
                    stroke="#22c55e" 
                    strokeWidth="6"
                    strokeDasharray={`${(countdown / 10) * 283} 283`}
                    strokeLinecap="round"
                    transform="rotate(-90 50 50)"
                  />
                </svg>
                <span className="countdown-number">{countdown}</span>
              </div>
              <div className="phase-label">Делайте ставки!</div>
            </div>
          ) : phase === 'waiting' ? (
            <div className="overlay-content waiting">
              <div className="waiting-spinner"></div>
              <div className="phase-label">Следующий раунд...</div>
            </div>
          ) : (
            <div className="overlay-content running">
              <div className={`multiplier-display ${phase === 'crashed' ? 'crashed' : ''}`}>
                {multiplier.toFixed(2)}x
              </div>
              {phase === 'crashed' && (
                <div className="crashed-label">КРАХ!</div>
              )}
            </div>
          )}
        </div>
      </div>
      
      {/* Controls Panel */}
      <div className="crash-controls">
        {/* Bet Amount */}
        <div className="control-group">
          <label>Ставка</label>
          <div className="bet-input-row">
            <button 
              className="bet-adjust"
              onClick={() => setBetAmount(Math.max(1, betAmount / 2))}
              disabled={phase !== 'betting' || myBet}
            >
              ½
            </button>
            <div className="bet-input">
              <span className="currency-icon">💰</span>
              <input
                type="number"
                value={betAmount}
                onChange={(e) => setBetAmount(Math.max(1, parseFloat(e.target.value) || 1))}
                disabled={phase !== 'betting' || myBet}
              />
            </div>
            <button 
              className="bet-adjust"
              onClick={() => setBetAmount(Math.min(user?.balance || 10000, betAmount * 2))}
              disabled={phase !== 'betting' || myBet}
            >
              x2
            </button>
          </div>
        </div>
        
        {/* Auto Cashout */}
        <div className="control-group">
          <div className="auto-cashout-header">
            <label>Авто-вывод</label>
            <button 
              className={`toggle-btn ${autoCashoutEnabled ? 'active' : ''}`}
              onClick={() => setAutoCashoutEnabled(!autoCashoutEnabled)}
              disabled={phase !== 'betting' || myBet}
            >
              {autoCashoutEnabled ? 'ВКЛ' : 'ВЫКЛ'}
            </button>
          </div>
          {autoCashoutEnabled && (
            <div className="auto-input">
              <input
                type="number"
                step="0.1"
                min="1.1"
                placeholder="2.00"
                value={autoCashout || ''}
                onChange={(e) => setAutoCashout(parseFloat(e.target.value) || null)}
                disabled={phase !== 'betting' || myBet}
              />
              <span>x</span>
            </div>
          )}
        </div>
        
        {/* My Bet Status */}
        {myBet && (
          <div className="my-bet-status">
            <div className="bet-info">
              <span>Ваша ставка:</span>
              <span className="bet-value">{myBet.bet}₽</span>
            </div>
            {myCashout ? (
              <div className="cashout-info win">
                <span>Выигрыш:</span>
                <span className="win-value">+{myCashout.win.toFixed(2)}₽</span>
              </div>
            ) : phase === 'running' ? (
              <div className="potential-info">
                <span>Потенциал:</span>
                <span className="potential-value">{(myBet.bet * multiplier).toFixed(2)}₽</span>
              </div>
            ) : phase === 'crashed' && !myCashout ? (
              <div className="cashout-info lose">
                <span>Проигрыш:</span>
                <span className="lose-value">-{myBet.bet}₽</span>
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
            {loading ? 'Загрузка...' : `ИГРАТЬ ${betAmount}₽`}
          </button>
        ) : phase === 'running' && myBet && !myCashout ? (
          <button 
            className="action-btn cashout"
            onClick={cashout}
            disabled={loading}
            data-testid="crash-cashout-btn"
          >
            ВЫВЕСТИ {(myBet.bet * multiplier).toFixed(2)}₽
          </button>
        ) : (
          <button className="action-btn disabled" disabled>
            {phase === 'waiting' ? 'ОЖИДАНИЕ...' : 
             phase === 'betting' && myBet ? 'СТАВКА ПРИНЯТА' :
             myCashout ? 'ВЫВЕДЕНО!' :
             phase === 'crashed' ? 'СЛЕДУЮЩИЙ РАУНД...' : 'ИДЕТ ИГРА...'}
          </button>
        )}
      </div>
      
      {/* Players Panel */}
      <div className="crash-players">
        <div className="players-header">
          <span>👥 Игроки ({bets.length})</span>
          <span>💰 {bets.reduce((s, b) => s + b.bet, 0)}₽</span>
        </div>
        <div className="players-list">
          {bets.slice(0, 10).map((bet, i) => {
            const cashoutData = cashouts.find(c => c.user_id === bet.user_id);
            return (
              <div key={bet.user_id || i} className={`player-item ${cashoutData ? 'cashed' : phase === 'crashed' ? 'lost' : ''}`}>
                <div className="player-left">
                  <span className="player-avatar">👤</span>
                  <span className="player-name">{bet.username || 'Игрок'}</span>
                </div>
                <div className="player-right">
                  <span className="player-bet">{bet.bet}₽</span>
                  {cashoutData ? (
                    <span className="player-win">+{cashoutData.win.toFixed(0)}₽</span>
                  ) : phase === 'crashed' ? (
                    <span className="player-lost">✗</span>
                  ) : null}
                </div>
              </div>
            );
          })}
        </div>
      </div>
      
      {/* Footer */}
      <div className="crash-footer">
        <div className="fair-info">
          <span>🛡️ Provably Fair</span>
        </div>
        <div className="seed-info">
          Hash: {serverSeedHash?.slice(0, 12)}...
        </div>
      </div>
    </div>
  );
};

export default CrashGameRealtime;
