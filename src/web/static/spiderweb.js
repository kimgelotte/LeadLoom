/**
 * LeadLoom - Spiderweb Background
 * Interactive particle network canvas. Uses theme colors from CSS when available.
 */
(function () {
    const canvas = document.getElementById('spiderweb');
    if (!canvas) return;

    const ctx = canvas.getContext('2d');
    if (!ctx) return;

    function getThemeRgb() {
        const style = getComputedStyle(document.documentElement);
        const border = style.getPropertyValue('--border').trim();
        if (border && border.startsWith('#')) {
            const hex = border.slice(1);
            const r = parseInt(hex.slice(0, 2), 16);
            const g = parseInt(hex.slice(2, 4), 16);
            const b = parseInt(hex.slice(4, 6), 16);
            return `${r}, ${g}, ${b}`;
        }
        return '216, 195, 165';
    }

    let particles = [];
    const config = {
        particleCount: 120,
        maxDistance: 160,
        mouseDistance: 200,
        particleSpeed: 0.6,
        particleRadius: 2,
        get lineColor() { return getThemeRgb(); },
        get particleColor() { return getThemeRgb(); }
    };

    let mouse = { x: null, y: null };

    function resizeCanvas() {
        canvas.width = window.innerWidth;
        canvas.height = window.innerHeight;
    }

    window.addEventListener('resize', resizeCanvas);
    window.addEventListener('mousemove', function (e) {
        mouse.x = e.clientX;
        mouse.y = e.clientY;
    });
    window.addEventListener('mouseleave', function () {
        mouse.x = null;
        mouse.y = null;
    });

    resizeCanvas();

    class Particle {
        constructor() {
            this.x = Math.random() * canvas.width;
            this.y = Math.random() * canvas.height;
            this.vx = (Math.random() - 0.5) * config.particleSpeed;
            this.vy = (Math.random() - 0.5) * config.particleSpeed;
        }

        update() {
            if (this.x < 0 || this.x > canvas.width) this.vx *= -1;
            if (this.y < 0 || this.y > canvas.height) this.vy *= -1;
            this.x += this.vx;
            this.y += this.vy;
        }

        draw() {
            ctx.beginPath();
            ctx.arc(this.x, this.y, config.particleRadius, 0, Math.PI * 2);
            ctx.fillStyle = 'rgba(' + config.particleColor + ', 0.5)';
            ctx.fill();
        }
    }

    function init() {
        particles = [];
        for (let i = 0; i < config.particleCount; i++) {
            particles.push(new Particle());
        }
    }

    function connect() {
        for (let i = 0; i < particles.length; i++) {
            for (let j = i + 1; j < particles.length; j++) {
                const dx = particles[i].x - particles[j].x;
                const dy = particles[i].y - particles[j].y;
                const distance = Math.sqrt(dx * dx + dy * dy);

                if (distance < config.maxDistance) {
                    const opacity = 1 - (distance / config.maxDistance);
                    ctx.strokeStyle = 'rgba(' + config.lineColor + ', ' + (opacity * 0.2) + ')';
                    ctx.lineWidth = 1;
                    ctx.beginPath();
                    ctx.moveTo(particles[i].x, particles[i].y);
                    ctx.lineTo(particles[j].x, particles[j].y);
                    ctx.stroke();
                }
            }

            if (mouse.x != null && mouse.y != null) {
                const dxMouse = particles[i].x - mouse.x;
                const dyMouse = particles[i].y - mouse.y;
                const mouseDist = Math.sqrt(dxMouse * dxMouse + dyMouse * dyMouse);

                if (mouseDist < config.mouseDistance) {
                    const opacity = 1 - (mouseDist / config.mouseDistance);
                    ctx.strokeStyle = 'rgba(' + config.lineColor + ', ' + (opacity * 0.5) + ')';
                    ctx.lineWidth = 1.5;
                    ctx.beginPath();
                    ctx.moveTo(particles[i].x, particles[i].y);
                    ctx.lineTo(mouse.x, mouse.y);
                    ctx.stroke();
                }
            }
        }
    }

    function animate() {
        ctx.clearRect(0, 0, canvas.width, canvas.height);

        particles.forEach(function (p) {
            p.update();
            p.draw();
        });

        connect();
        requestAnimationFrame(animate);
    }

    init();
    animate();
})();
