%% DBV Embedded Acoustic Recorder -- capture TS stream via the Python lib
%
% Calls dbv_edge (Python) directly from MATLAB and lands N seconds of
% time-series samples in the workspace as int16 -- no temp files.
%
% One-time setup:
%   1. Point MATLAB at the Python that has dbv_edge installed
%      (pip install -e . from the repo root), e.g.:
%        pyenv('Version', 'C:\path\to\python.exe')
%      pyenv is sticky per MATLAB session; run with no args to inspect.
%   2. MATLAB caches imported Python modules -- after editing the .py
%      helper, refresh it with:
%        py.importlib.reload(py.importlib.import_module('matlab_capture_ts'));
%
% CTV
% 7/27/2026

%% [1] Capture settings
cmd_port    = 'COM14';      % command (CDC1) port
stream_port = 'COM13';      % stream (CDC0) port
freq        = 125000;       % sample rate in Hz
seconds     = 5;            % capture duration

% Make the helper module importable (examples dir on the Python path)
here = fileparts(mfilename('fullpath'));
if count(py.sys.path, here) == 0
    insert(py.sys.path, int32(0), here);
end

%% [2] Capture: blocks for `seconds`, returns (pcm bytes, fs, gap count)
res = py.matlab_capture_ts.capture_ts(cmd_port, stream_port, freq, seconds);

x    = typecast(uint8(res{1}), 'int16');   % int16 ADC codes
fs   = double(res{2});                     % device-echoed rate (exact)
gaps = double(res{3});                     % >0 => missing samples

v = double(x) * 4.096 / 32768;             % ADC codes -> volts (pre-amp specific)

fprintf('%d samples @ %d Hz (%.2f s), rms = %.4f V, gaps = %d\n', ...
        numel(x), fs, numel(x) / fs, rms(v), gaps);

%% [3] Plot
t = (0:numel(v) - 1) / fs;

figure;
plot(t, v);
grid on;
xlabel('Time (s)'); ylabel('Amplitude (V)');
title(sprintf('EAR TS capture: %.1f s @ %d Hz', numel(x) / fs, fs));
