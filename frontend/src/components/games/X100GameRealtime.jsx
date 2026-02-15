import React, { useState, useEffect, useRef, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { toast } from 'sonner';
import { useAuth } from '../../App';

const BACKEND_URL = process.env.REACT_APP_BACKEND_URL;
const WS_URL = BACKEND_URL.replace('https://', 'wss://').replace('http://', 'ws://');

// Sector configuration matching backend
const X100_SECTORS = [
  { id: 1, multiplier: 1, color: '#6B7280', name: '1x' },
  { id: 2, multiplier: 2, color: '#3B82F6', name: '2x' },
  { id: 3, multiplier: 5, color: '#10B981', name: '5x' },
  { id: 4, multiplier: 10, color: '#F59E0B', name: '10x' },
  { id: 5, multiplier: 50, color: '#F97316', name: '50x' },
  { id: 6, multiplier: 100, color: '#EF4444', name: '100x' },
];

const X100GameRealtime = () => {
  const { user, updateBalance } = useAuth();
  const navigate = useNavigate();
  
  // Game state
  const [phase, setPhase] = useState('waiting');
  const [countdown, setCountdown] = useState(15);
  const [roundId, setRoundId] = useState(null);
  const [serverSeedHash, setServerSeedHash] = useState('');
  const [resultSector, setResultSector] = useState(null);
  
  // Bets per sector
  const [sectorTotals, setSectorTotals] = useState({});
  const [myBets, setMyBets] = useState([]);
  
  // Winners/Losers
  const [winners, setWinners] = useState([]);
  const [losers, setLosers] = useState([]);
  
  // History
  const [history, setHistory] = useState([]);
  
  // Controls
  const [betAmount, setBetAmount] = useState(10);
  const [selectedSector, setSelectedSector] = useState(2);
  const [loading, setLoading] = useState(false);
  
  // Animation
  const [wheelRotation, setWheelRotation] = useState(0);
  const [isSpinning, setIsSpinning] = useState(false);
  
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
  
  // Handle WebSocket messages
  const handleWebSocketMessage = (data) => {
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
          setResultSector(null);
          setMyBets([]);
          setWinners([]);
          setLosers([]);
          setSectorTotals({});
          setIsSpinning(false);
        }
        
        if (data.phase === 'spinning') {
          setIsSpinning(true);
        }
        
        if (data.betting_time) setCountdown(data.betting_time);
        break;
        
      case 'betting_countdown':
        setCountdown(data.seconds);
        if (data.sector_totals) setSectorTotals(data.sector_totals);
        break;
        
      case 'new_bet':
        // Update sector totals
        setSectorTotals(prev => ({
          ...prev,
          [data.sector]: (prev[data.sector] || 0) + data.bet
        }));
        break;
        
      case 'result':
        setPhase('result');
        setResultSector(data.result);
        setWinners(data.winners || []);
        setLosers(data.losers || []);
        setIsSpinning(false);
        
        // Animate wheel to result
        spinWheelToResult(data.result.multiplier);
        
        // Update history
        setHistory(prev => [{
          round_id: data.round_id,
          result_multiplier: data.result.multiplier,
          server_seed: data.server_seed
        }, ...prev].slice(0, 20));
        
        // Check if we won
        const myWin = data.winners?.find(w => w.user_id === user?.id);
        const myLose = data.losers?.find(l => l.user_id === user?.id);
        
        if (myWin) {
          toast.success(`Won ${myWin.win.toFixed(2)}₽ at x${myWin.sector}!`);
          refreshBalance();
        } else if (myLose) {
          toast.error(`Lost! Result: x${data.result.multiplier}`);
        }
        break;
        
      case 'ping':
        wsRef.current?.send(JSON.stringify({ type: 'pong' }));
        break;
    }
  };
  
  // Spin wheel animation
  const spinWheelToResult = (resultMultiplier) => {
    // Find the sector index
    const sectorIndex = X100_SECTORS.findIndex(s => s.multiplier === resultMultiplier);
    const sectorAngle = 360 / X100_SECTORS.length;
    
    // Calculate final rotation (5 full spins + land on sector)
    const fullSpins = 5 * 360;
    const targetAngle = sectorIndex * sectorAngle + sectorAngle / 2;
    const finalRotation = fullSpins + (360 - targetAngle);
    
    setWheelRotation(prev => prev + finalRotation);
  };
  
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
  
  // Place bet
  const placeBet = async () => {
    if (!user) return navigate('/login');
    if (user.balance < betAmount) return toast.error('Insufficient balance');
    if (phase !== 'betting') return toast.error('Bets not accepted');
    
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
          sector: selectedSector,
          bet: betAmount
        })
      });
      
      const data = await res.json();
      if (data.success) {
        setMyBets(prev => [...prev, { sector: selectedSector, bet: betAmount }]);
        updateBalance(data.balance);
        toast.success(`Bet placed on x${selectedSector}!`);
      } else {
        toast.error(data.detail || 'Failed to place bet');
      }
    } catch (e) {
      toast.error('Connection error');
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
  
  // Calculate total bet on each sector
  const getTotalBetOnSector = (multiplier) => {
    return sectorTotals[multiplier] || 0;
  };
  
  // My bet on specific sector
  const getMyBetOnSector = (multiplier) => {
    return myBets.filter(b => b.sector === multiplier).reduce((sum, b) => sum + b.bet, 0);
  };
  
  return (
    <div className="x100-realtime-container" data-testid="x100-realtime">
      {/* History Bar */}
      <div className="x100-history-bar">
        <div className="history-label">
          <i className="fa-solid fa-clock-rotate-left"></i>
          <span>History</span>
        </div>
        <div className="history-items">
          {history.slice(0, 15).map((h, i) => {
            const sector = X100_SECTORS.find(s => s.multiplier === h.result_multiplier);
            return (
              <div 
                key={h.round_id || i} 
                className="history-chip"
                style={{ backgroundColor: sector?.color || '#6B7280' }}
              >
                x{h.result_multiplier}
              </div>
            );
          })}
        </div>
      </div>
      
      {/* Main Game Area */}
      <div className="x100-main">
        {/* Wheel Display */}
        <div className="x100-wheel-section">
          <div className="wheel-container">
            {/* Pointer */}
            <div className="wheel-pointer">
              <i className="fa-solid fa-caret-down"></i>
            </div>
            
            {/* Wheel */}
            <svg 
              viewBox="0 0 300 300" 
              className="x100-wheel"
              style={{ 
                transform: `rotate(${wheelRotation}deg)`,
                transition: isSpinning ? 'transform 5s cubic-bezier(0.17, 0.67, 0.12, 0.99)' : 'none'
              }}
            >
              {X100_SECTORS.map((sector, i) => {
                const segmentAngle = 360 / X100_SECTORS.length;
                const startAngle = i * segmentAngle - 90;
                const endAngle = (i + 1) * segmentAngle - 90;
                const startRad = (startAngle * Math.PI) / 180;
                const endRad = (endAngle * Math.PI) / 180;
                const x1 = 150 + 140 * Math.cos(startRad);
                const y1 = 150 + 140 * Math.sin(startRad);
                const x2 = 150 + 140 * Math.cos(endRad);
                const y2 = 150 + 140 * Math.sin(endRad);
                
                // Label position
                const midAngle = (startAngle + endAngle) / 2;
                const midRad = (midAngle * Math.PI) / 180;
                const labelX = 150 + 100 * Math.cos(midRad);
                const labelY = 150 + 100 * Math.sin(midRad);
                
                return (
                  <g key={sector.id}>
                    <path
                      d={`M 150 150 L ${x1} ${y1} A 140 140 0 0 1 ${x2} ${y2} Z`}
                      fill={sector.color}
                      stroke="#1a1a2e"
                      strokeWidth="2"
                    />
                    <text
                      x={labelX}
                      y={labelY}
                      textAnchor="middle"
                      dominantBaseline="middle"
                      fill="white"
                      fontSize="18"
                      fontWeight="bold"
                      style={{ 
                        transform: `rotate(${midAngle + 90}deg)`,
                        transformOrigin: `${labelX}px ${labelY}px`
                      }}
                    >
                      {sector.name}
                    </text>
                  </g>
                );
              })}
              <circle cx="150" cy="150" r="40" fill="#1a1a2e" stroke="#fbbf24" strokeWidth="3"/>
              <text x="150" y="155" textAnchor="middle" fill="#fbbf24" fontSize="20" fontWeight="bold">X100</text>
            </svg>
            
            {/* Phase Overlay */}
            {phase === 'betting' && (
              <div className="wheel-overlay betting">
                <div className="countdown-display">{countdown}</div>
                <div className="phase-text">Place your bets!</div>
              </div>
            )}
            
            {phase === 'result' && resultSector && (
              <div className="wheel-overlay result" style={{ borderColor: resultSector.color }}>
                <div className="result-multiplier" style={{ color: resultSector.color }}>
                  x{resultSector.multiplier}
                </div>
                <div className="result-text">
                  {winners.some(w => w.user_id === user?.id) ? 'YOU WON!' : 'Result'}
                </div>
              </div>
            )}
          </div>
        </div>
        
        {/* Betting Panel */}
        <div className="x100-betting-panel">
          <h3>
            <i className="fa-solid fa-coins"></i> 
            {phase === 'betting' ? 'Select Sector & Place Bet' : 'Bets'}
          </h3>
          
          {/* Bet Amount */}
          <div className="bet-amount-section">
            <label>Bet Amount</label>
            <div className="bet-input-group">
              <button onClick={() => setBetAmount(Math.max(1, betAmount / 2))} disabled={phase !== 'betting'}>½</button>
              <input 
                type="number" 
                value={betAmount}
                onChange={(e) => setBetAmount(Math.max(1, parseFloat(e.target.value) || 1))}
                disabled={phase !== 'betting'}
              />
              <span className="currency">₽</span>
              <button onClick={() => setBetAmount(Math.min(user?.balance || 10000, betAmount * 2))} disabled={phase !== 'betting'}>×2</button>
            </div>
          </div>
          
          {/* Sector Buttons */}
          <div className="sector-buttons">
            {X100_SECTORS.map(sector => {
              const totalBet = getTotalBetOnSector(sector.multiplier);
              const myBet = getMyBetOnSector(sector.multiplier);
              const isSelected = selectedSector === sector.multiplier;
              const isWinning = resultSector?.multiplier === sector.multiplier;
              
              return (
                <button
                  key={sector.id}
                  className={`sector-btn ${isSelected ? 'selected' : ''} ${isWinning ? 'winning' : ''}`}
                  style={{ 
                    backgroundColor: isSelected ? sector.color : 'transparent',
                    borderColor: sector.color,
                    color: isSelected ? 'white' : sector.color
                  }}
                  onClick={() => setSelectedSector(sector.multiplier)}
                  disabled={phase !== 'betting'}
                >
                  <div className="sector-multiplier">{sector.name}</div>
                  <div className="sector-stats">
                    <span className="total-bet">{totalBet > 0 ? `${totalBet}₽` : '-'}</span>
                    {myBet > 0 && <span className="my-bet">Your: {myBet}₽</span>}
                  </div>
                </button>
              );
            })}
          </div>
          
          {/* Action Button */}
          <button
            className="action-btn"
            onClick={placeBet}
            disabled={loading || phase !== 'betting' || !user}
            data-testid="x100-bet-btn"
          >
            {loading ? (
              <><i className="fa-solid fa-spinner fa-spin"></i> Processing...</>
            ) : phase === 'betting' ? (
              <><i className="fa-solid fa-plus"></i> Bet {betAmount}₽ on x{selectedSector}</>
            ) : (
              <>{phase === 'spinning' ? 'Spinning...' : phase === 'result' ? 'Next round...' : 'Waiting...'}</>
            )}
          </button>
          
          {/* My Bets */}
          {myBets.length > 0 && (
            <div className="my-bets-summary">
              <h4>Your Bets</h4>
              {myBets.map((bet, i) => {
                const sector = X100_SECTORS.find(s => s.multiplier === bet.sector);
                const isWin = resultSector?.multiplier === bet.sector;
                return (
                  <div key={i} className={`my-bet-item ${isWin ? 'win' : phase === 'result' ? 'lose' : ''}`}>
                    <span style={{ color: sector?.color }}>{bet.sector}x</span>
                    <span>{bet.bet}₽</span>
                    {isWin && <span className="win-amount">+{(bet.bet * bet.sector).toFixed(0)}₽</span>}
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
      
      {/* Winners Panel */}
      {phase === 'result' && winners.length > 0 && (
        <div className="x100-winners-panel">
          <h3><i className="fa-solid fa-trophy"></i> Winners</h3>
          <div className="winners-list">
            {winners.slice(0, 10).map((w, i) => (
              <div key={i} className="winner-item">
                <span className="winner-name">{w.username || 'Player'}</span>
                <span className="winner-bet">{w.bet}₽ on x{w.sector}</span>
                <span className="winner-win">+{w.win.toFixed(0)}₽</span>
              </div>
            ))}
          </div>
        </div>
      )}
      
      {/* Provably Fair Info */}
      <div className="x100-fair-info">
        <i className="fa-solid fa-shield-check"></i>
        <span>Server Seed Hash: {serverSeedHash?.slice(0, 16)}...</span>
      </div>
    </div>
  );
};

export default X100GameRealtime;
