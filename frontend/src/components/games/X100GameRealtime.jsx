import React, { useState, useEffect, useRef, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { toast } from 'sonner';
import { useAuth } from '../../App';
import './x100-game.css';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const WS_URL = BACKEND_URL.replace('https://', 'wss://').replace('http://', 'ws://');

// Multiplier bars configuration matching the reference design
const MULTIPLIER_BARS = [
  { id: 1, multiplier: 2, color: '#5B8DEF', gradient: 'linear-gradient(90deg, #4A7FE8 0%, #6B9DF5 100%)' },
  { id: 2, multiplier: 3, color: '#4ADE80', gradient: 'linear-gradient(90deg, #22C55E 0%, #6EE7A0 100%)' },
  { id: 3, multiplier: 10, color: '#F59E0B', gradient: 'linear-gradient(90deg, #F59E0B 0%, #FBBF24 100%)' },
  { id: 4, multiplier: 15, color: '#A855F7', gradient: 'linear-gradient(90deg, #9333EA 0%, #C084FC 100%)' },
  { id: 5, multiplier: 20, color: '#EC4899', gradient: 'linear-gradient(90deg, #DB2777 0%, #F472B6 100%)' },
  { id: 6, multiplier: 100, color: '#F87171', gradient: 'linear-gradient(90deg, #EF4444 0%, #FCA5A5 100%)' },
];

const X100GameRealtime = () => {
  const { user, updateBalance } = useAuth();
  const navigate = useNavigate();
  
  // Game state
  const [phase, setPhase] = useState('waiting');
  const [countdown, setCountdown] = useState(15);
  const [roundId, setRoundId] = useState(null);
  const [serverSeedHash, setServerSeedHash] = useState('');
  const [resultMultiplier, setResultMultiplier] = useState(null);
  
  // Bets per multiplier
  const [multiplierTotals, setMultiplierTotals] = useState({});
  const [multiplierPlayers, setMultiplierPlayers] = useState({});
  const [myBets, setMyBets] = useState([]);
  
  // Winners/Losers
  const [winners, setWinners] = useState([]);
  
  // History
  const [history, setHistory] = useState([]);
  
  // Controls
  const [betAmount, setBetAmount] = useState(1);
  const [loading, setLoading] = useState(false);
  
  // Animation state
  const [spinningMultiplier, setSpinningMultiplier] = useState(null);
  const [isAnimating, setIsAnimating] = useState(false);
  
  // WebSocket
  const wsRef = useRef(null);
  const reconnectTimeoutRef = useRef(null);
  
  // Connect to WebSocket
  const connectWebSocket = useCallback(() => {
    if (wsRef.current?.readyState === WebSocket.OPEN) return;
    
    try {
      wsRef.current = new WebSocket(`${WS_URL}/api/x100/ws`);
      
      wsRef.current.onopen = () => {
        console.log('X100 WebSocket connected');
        if (user?.id) {
          wsRef.current.send(JSON.stringify({ type: 'auth', user_id: user.id }));
        }
      };
      
      wsRef.current.onmessage = (event) => {
        const data = JSON.parse(event.data);
        handleWebSocketMessage(data);
      };
      
      wsRef.current.onclose = () => {
        console.log('X100 WebSocket disconnected');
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
  
  // Spin animation
  const runSpinAnimation = useCallback((finalMultiplier) => {
    setIsAnimating(true);
    const multipliers = MULTIPLIER_BARS.map(b => b.multiplier);
    let currentIndex = 0;
    let speed = 50;
    let iterations = 0;
    const maxIterations = 30;
    
    const animate = () => {
      if (iterations >= maxIterations) {
        setSpinningMultiplier(finalMultiplier);
        setIsAnimating(false);
        return;
      }
      
      setSpinningMultiplier(multipliers[currentIndex]);
      currentIndex = (currentIndex + 1) % multipliers.length;
      iterations++;
      
      // Slow down gradually
      speed = Math.min(speed + 15, 300);
      setTimeout(animate, speed);
    };
    
    animate();
  }, []);
  
  // Handle WebSocket messages
  const handleWebSocketMessage = useCallback((data) => {
    switch (data.type) {
      case 'init':
        setRoundId(data.round_id);
        setPhase(data.phase);
        setServerSeedHash(data.server_seed_hash);
        setHistory(data.history || []);
        break;
        
      case 'phase_change':
        setPhase(data.phase);
        setRoundId(data.round_id);
        if (data.server_seed_hash) setServerSeedHash(data.server_seed_hash);
        
        if (data.phase === 'waiting' || data.phase === 'betting') {
          setResultMultiplier(null);
          setMyBets([]);
          setWinners([]);
          setMultiplierTotals({});
          setMultiplierPlayers({});
          setSpinningMultiplier(null);
        }
        
        if (data.betting_time) setCountdown(data.betting_time);
        break;
        
      case 'betting_countdown':
        setCountdown(data.seconds);
        if (data.sector_totals) setMultiplierTotals(data.sector_totals);
        break;
        
      case 'new_bet':
        setMultiplierTotals(prev => ({
          ...prev,
          [data.sector]: (prev[data.sector] || 0) + data.bet
        }));
        setMultiplierPlayers(prev => ({
          ...prev,
          [data.sector]: (prev[data.sector] || 0) + 1
        }));
        break;
        
      case 'result':
        setPhase('result');
        const result = data.result?.multiplier || data.result_multiplier;
        
        // Run spin animation
        runSpinAnimation(result);
        
        setTimeout(() => {
          setResultMultiplier(result);
          setWinners(data.winners || []);
          
          // Update history
          setHistory(prev => [{
            round_id: data.round_id,
            result_multiplier: result,
            server_seed: data.server_seed
          }, ...prev].slice(0, 20));
          
          // Check if we won
          const myWin = data.winners?.find(w => w.user_id === user?.id);
          const myLostBets = myBets.filter(b => b.multiplier !== result);
          
          if (myWin) {
            toast.success(`Выигрыш ${myWin.win.toFixed(2)}₽ на x${myWin.sector}!`);
            refreshBalance();
          } else if (myLostBets.length > 0) {
            toast.error(`Результат: x${result}`);
          }
        }, 3000);
        break;
        
      case 'ping':
        wsRef.current?.send(JSON.stringify({ type: 'pong' }));
        break;
    }
  }, [user, myBets, runSpinAnimation]);
  
  // Refresh balance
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
  
  // Place bet on multiplier
  const placeBet = async (multiplier) => {
    if (!user) return navigate('/login');
    if (user.balance < betAmount) return toast.error('Недостаточно средств');
    if (phase !== 'betting') return toast.error('Ставки не принимаются');
    
    setLoading(true);
    try {
      const token = localStorage.getItem('token');
      const res = await fetch(`${BACKEND_URL}/api/x100/bet`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify({
          sector: multiplier,
          bet: betAmount
        })
      });
      
      const data = await res.json();
      if (data.success) {
        setMyBets(prev => [...prev, { multiplier, bet: betAmount }]);
        updateBalance(data.balance);
        toast.success(`Ставка на x${multiplier}!`);
      } else {
        toast.error(data.detail || 'Ошибка ставки');
      }
    } catch (e) {
      toast.error('Ошибка соединения');
    }
    setLoading(false);
  };
  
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
  
  // Get my bet on specific multiplier
  const getMyBetOnMultiplier = (multiplier) => {
    return myBets.filter(b => b.multiplier === multiplier).reduce((sum, b) => sum + b.bet, 0);
  };
  
  // Get color for history item
  const getHistoryColor = (mult) => {
    const bar = MULTIPLIER_BARS.find(b => b.multiplier === mult);
    return bar?.color || '#6B7280';
  };
  
  return (
    <div className="x100-container" data-testid="x100-realtime">
      {/* Header with timer */}
      <div className="x100-header">
        <div className="x100-timer-card">
          <div className="timer-label">
            {phase === 'betting' ? 'Начало' : phase === 'result' ? 'Результат' : 'Ожидание'}
          </div>
          <div className="timer-value">
            {phase === 'betting' ? countdown : phase === 'result' ? `x${resultMultiplier || '?'}` : '...'}
          </div>
          {phase === 'betting' && (
            <div className="timer-progress">
              <div 
                className="timer-progress-bar" 
                style={{ width: `${(countdown / 15) * 100}%` }}
              />
            </div>
          )}
        </div>
      </div>
      
      {/* History bar */}
      <div className="x100-history">
        {history.slice(0, 10).map((h, i) => (
          <div 
            key={h.round_id || i}
            className="history-badge"
            style={{ backgroundColor: getHistoryColor(h.result_multiplier) }}
          >
            x{h.result_multiplier}
          </div>
        ))}
      </div>
      
      {/* Bet amount selector */}
      <div className="x100-bet-selector">
        <div className="bet-input-wrapper">
          <span className="coin-icon">💰</span>
          <input
            type="number"
            value={betAmount}
            onChange={(e) => setBetAmount(Math.max(1, parseFloat(e.target.value) || 1))}
            min="1"
            disabled={phase !== 'betting'}
          />
        </div>
        <div className="bet-quick-buttons">
          {[1, 5, 10, 50, 100].map(amount => (
            <button
              key={amount}
              onClick={() => setBetAmount(amount)}
              className={betAmount === amount ? 'active' : ''}
              disabled={phase !== 'betting'}
            >
              {amount}
            </button>
          ))}
        </div>
      </div>
      
      {/* Multiplier bars */}
      <div className="x100-bars">
        {MULTIPLIER_BARS.map(bar => {
          const isWinner = resultMultiplier === bar.multiplier;
          const isSpinning = spinningMultiplier === bar.multiplier;
          const myBet = getMyBetOnMultiplier(bar.multiplier);
          const totalBet = multiplierTotals[bar.multiplier] || 0;
          const totalPlayers = multiplierPlayers[bar.multiplier] || 0;
          
          return (
            <div key={bar.id} className="bar-section">
              {/* Player avatars on left */}
              {myBet > 0 && (
                <div className="bar-my-bet">
                  <div className="my-avatar">👤</div>
                  <span className="my-bet-amount">💰 {myBet}</span>
                </div>
              )}
              
              {/* Main bar button */}
              <button
                className={`multiplier-bar ${isWinner ? 'winner' : ''} ${isSpinning ? 'spinning' : ''} ${myBet > 0 ? 'has-bet' : ''}`}
                style={{ background: bar.gradient }}
                onClick={() => placeBet(bar.multiplier)}
                disabled={loading || phase !== 'betting'}
                data-testid={`x100-bar-${bar.multiplier}`}
              >
                <span className="bar-multiplier">x{bar.multiplier}</span>
                {isWinner && <span className="winner-badge">WIN!</span>}
              </button>
              
              {/* Stats on right */}
              <div className="bar-stats">
                <div className="stat-item">
                  <span className="stat-icon">👥</span>
                  <span className="stat-value">{totalPlayers}</span>
                </div>
                <div className="stat-item">
                  <span className="stat-icon">💰</span>
                  <span className="stat-value">{totalBet}</span>
                </div>
              </div>
            </div>
          );
        })}
      </div>
      
      {/* My bets summary */}
      {myBets.length > 0 && (
        <div className="x100-my-bets">
          <div className="my-bets-title">Ваши ставки</div>
          <div className="my-bets-list">
            {myBets.map((bet, i) => {
              const bar = MULTIPLIER_BARS.find(b => b.multiplier === bet.multiplier);
              const isWin = resultMultiplier === bet.multiplier;
              return (
                <div 
                  key={i} 
                  className={`my-bet-chip ${isWin ? 'win' : resultMultiplier ? 'lose' : ''}`}
                  style={{ borderColor: bar?.color }}
                >
                  <span style={{ color: bar?.color }}>x{bet.multiplier}</span>
                  <span>{bet.bet}₽</span>
                  {isWin && <span className="win-amount">+{(bet.bet * bet.multiplier).toFixed(0)}₽</span>}
                </div>
              );
            })}
          </div>
        </div>
      )}
      
      {/* Winners panel */}
      {winners.length > 0 && phase === 'result' && (
        <div className="x100-winners">
          <div className="winners-title">🏆 Победители</div>
          <div className="winners-list">
            {winners.slice(0, 5).map((w, i) => (
              <div key={i} className="winner-row">
                <span className="winner-name">{w.username || 'Игрок'}</span>
                <span className="winner-amount">+{w.win.toFixed(0)}₽</span>
              </div>
            ))}
          </div>
        </div>
      )}
      
      {/* Footer info */}
      <div className="x100-footer">
        <div className="fair-badge">
          <span className="shield-icon">🛡️</span>
          <span>Provably Fair</span>
        </div>
        <div className="round-info">
          Round #{roundId?.slice(-6) || '...'}
        </div>
      </div>
    </div>
  );
};

export default X100GameRealtime;
