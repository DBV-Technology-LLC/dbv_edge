% SPDX-FileCopyrightText: 2026 DBV Technology LLC
% SPDX-License-Identifier: LGPL-3.0-or-later

%% DBV Embedded Acoustic Recorder MAT processing
%
%
% This script compares FFT stream coefficients to those calculated direclty
%    from the TS raw data stream for validation.
%
% CTV
% 7/24/2026

%% [1] Load the FFT coefficients from capture.mat
load('fft_test_12kHz.mat')          % data [n_frames x n_bins] + settings

% Pull out the FFT info from the .mat
freq  = double(freq);  
nfft = double(nfft);  
ws = double(ws);
ovl   = double(ovl);   
decim = double(decim);
win   = strtrim(win);  
scale = strtrim(scale);

% scale fs down if decimation was set
fs  = freq / decim;
hop = floor(ws * (100 - ovl) / 100);
if hop == 0, hop = ws; end

% Convert encoded FFT coefficient data based on Type: TS | FFT?
% uint16 codes -> dBFS (DB: code = -dBFS*100, LIN: code = mag*65535)
if strcmp(scale, 'DB')
    dbfs = double(data) / -100;
else
    dbfs = 20 * log10(max(double(data), 1) / 65535);
end

% Create time axis / freq axis
t = (0:size(data, 1) - 1) * hop / fs;
f = (0:size(data, 2) - 1) * fs / nfft;

figure;
imagesc(t, f / 1000, dbfs'); axis xy
xlabel('Time (s)'); ylabel('Frequency (kHz)');
title(sprintf('Device FFT stream (%s, NFFT %d, %s)', win, nfft, scale));
cb = colorbar; ylabel(cb, 'dBFS'); clim([-96 0]);

%% [2] Load the Time Series data from capture.wav

[x, fs_wav] = audioread('sweep2.wav');   % int16 -> [-1, 1) full scale

switch win
    case 'RECT',            w = rectwin(ws);
    case 'HAMMING',         w = hamming(ws);
    case 'HANN',            w = hann(ws);
    case 'BLACKMAN',        w = blackman(ws);
    case 'BLACKMAN_HARRIS', w = blackmanharris(ws);
    case 'FLATTOP',         w = flattopwin(ws);
end

% Calculate comparable spectrogram to FFT above
[S, F, T] = spectrogram(x, w, ws - hop, nfft, fs_wav);
dbfs_wav = 20 * log10(2 * abs(S) / sum(w));   % full-scale sine = 0 dBFS

figure;
imagesc(T, F / 1000, dbfs_wav); axis xy
xlabel('Time (s)'); ylabel('Frequency (kHz)');
title(sprintf('Host spectrogram of capture.wav (%s, NFFT %d)', win, nfft));
cb = colorbar; ylabel(cb, 'dBFS'); clim([-96 0]);
