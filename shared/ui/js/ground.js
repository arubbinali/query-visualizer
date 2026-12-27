// Runs before anything is drawn, so that the first picture has the right colours already.
document.documentElement.dataset.ground = location.hash === "#light" ? "paper" : "dark";
