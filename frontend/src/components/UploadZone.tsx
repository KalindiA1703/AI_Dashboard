import React, { useState, useRef } from "react";
import type { InspectionResponse } from "../types";
import { API_BASE_URL, getAuthToken } from "../config/api";

interface UploadZoneProps {
  onUploadSuccess: (data: InspectionResponse) => void;
}

const MAX_SIZE_BYTES = 50 * 1024 * 1024; // 50 MiB limit

const EXECUTIVE_WORKFORCE_CSV = `Employee_ID,Department,Gender,Business_Travel,Performance_Rating,Salary,Monthly_Revenue,Attrition
EMP-101,Engineering,Female,Travel_Rarely,High,115000,145000,No
EMP-102,Sales,Male,Travel_Frequently,Medium,82000,210000,Yes
EMP-103,Sales,Female,Travel_Rarely,High,88000,240000,No
EMP-104,Marketing,Male,Non_Travel,Medium,76000,98000,No
EMP-105,Engineering,Male,Travel_Rarely,High,120000,160000,No
EMP-106,Engineering,Female,Travel_Frequently,Outstanding,130000,175000,No
EMP-107,Sales,Male,Travel_Rarely,Low,72000,130000,Yes
EMP-108,Marketing,Female,Travel_Rarely,High,84000,115000,Yes
EMP-109,Finance,Male,Non_Travel,High,95000,110000,No
EMP-110,Finance,Female,Travel_Rarely,Outstanding,102000,125000,No
EMP-111,Sales,Female,Travel_Frequently,High,91000,265000,No
EMP-112,Engineering,Male,Travel_Rarely,Medium,108000,140000,No
EMP-113,Sales,Male,Travel_Rarely,Medium,79000,195000,No
EMP-114,Marketing,Female,Travel_Frequently,Low,71000,89000,Yes
EMP-115,Finance,Male,Travel_Rarely,High,98000,118000,No
EMP-116,Engineering,Female,Non_Travel,High,112000,150000,No`;

const CLEANING_JOURNEY_CSV = `TransactionID,Region,Product,SalesAmount,UnitsSold
TRX-1001,North,Enterprise Suite,4500.00,3
TRX-1002,South,Analytics Standard,1200.50,1
TRX-1003,East,Cloud Connector,,2
TRX-1004, West ,Enterprise Suite,4500.00,3
TRX-1005,north,Security Shield,850.00,5
TRX-1001,North,Enterprise Suite,4500.00,3
TRX-1007,South,,3200.00,4
TRX-1008,East,Support Plan,-500.00,1
TRX-1009,North,Cloud Connector,1500.00,2`;

export const UploadZone: React.FC<UploadZoneProps> = ({ onUploadSuccess }) => {
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [datasetName, setDatasetName] = useState<string>("");
  const [isDragging, setIsDragging] = useState<boolean>(false);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [isUploading, setIsUploading] = useState<boolean>(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  const fileInputRef = useRef<HTMLInputElement>(null);

  const handleLoadSample = (filename: string, content: string) => {
    const blob = new Blob([content], { type: "text/csv;charset=utf-8;" });
    const file = new File([blob], filename, { type: "text/csv" });
    handleFileChange(file);
  };

  const formatFileSize = (bytes: number): string => {
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
  };

  const handleFileChange = (file: File) => {
    setErrorMessage(null);
    const ext = file.name.split(".").pop()?.toLowerCase();
    if (ext !== "csv" && ext !== "xlsx") {
      setErrorMessage("Unsupported file type. Please upload a valid .csv or .xlsx file.");
      setSelectedFile(null);
      return;
    }

    if (file.size > MAX_SIZE_BYTES) {
      setErrorMessage(
        `Selected file size (${formatFileSize(file.size)}) exceeds the 50 MiB streaming threshold.`
      );
      setSelectedFile(file);
      return;
    }

    setSelectedFile(file);
    if (!datasetName) {
      const baseName = file.name.substring(0, file.name.lastIndexOf(".")) || file.name;
      setDatasetName(baseName);
    }
  };

  const onDragOver = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const onDragLeave = () => {
    setIsDragging(false);
  };

  const onDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      handleFileChange(e.dataTransfer.files[0]);
    }
  };

  const triggerUpload = () => {
    if (!selectedFile) return;

    setIsUploading(true);
    setUploadProgress(0);
    setErrorMessage(null);

    const formData = new FormData();
    formData.append("file", selectedFile);
    if (datasetName.trim()) {
      formData.append("dataset_name", datasetName.trim());
    }
    formData.append("analysis_mode", "auto");

    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_BASE_URL}/api/datasets/upload`);
    xhr.withCredentials = true;
    const token = getAuthToken();
    if (token) {
      xhr.setRequestHeader("Authorization", `Bearer ${token}`);
    }

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) {
        const percent = Math.round((event.loaded / event.total) * 95);
        setUploadProgress(percent);
      }
    };

    xhr.onload = () => {
      setIsUploading(false);
      setUploadProgress(100);

      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          const responseData: InspectionResponse = JSON.parse(xhr.responseText);
          onUploadSuccess(responseData);
        } catch {
          setErrorMessage("Failed to parse backend response.");
        }
      } else {
        try {
          const errorJson = JSON.parse(xhr.responseText);
          setErrorMessage(errorJson.detail || `Upload failed with status ${xhr.status}`);
        } catch {
          setErrorMessage(`Server error: HTTP ${xhr.status}`);
        }
      }
    };

    xhr.onerror = () => {
      setIsUploading(false);
      setUploadProgress(null);
      setErrorMessage(`Network error: Unable to connect to backend on ${API_BASE_URL}. Ensure server is active.`);
    };

    xhr.send(formData);
  };

  return (
    <div className="card">
      {errorMessage && (
        <div className="alert-banner alert-error">
          <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <circle cx="12" cy="12" r="10" />
            <line x1="12" y1="8" x2="12" y2="12" />
            <line x1="12" y1="16" x2="12.01" y2="16" />
          </svg>
          <div>
            <strong>Upload Error:</strong> {errorMessage}
          </div>
        </div>
      )}

      <div
        className={`upload-zone ${isDragging ? "dragging" : ""}`}
        onDragOver={onDragOver}
        onDragLeave={onDragLeave}
        onDrop={onDrop}
        onClick={() => fileInputRef.current?.click()}
      >
        <input
          ref={fileInputRef}
          type="file"
          accept=".csv,.xlsx"
          style={{ display: "none" }}
          onChange={(e) => {
            if (e.target.files && e.target.files.length > 0) {
              handleFileChange(e.target.files[0]);
            }
          }}
        />

        <div className="upload-icon-wrapper">
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
            <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
            <polyline points="17 8 12 3 7 8" />
            <line x1="12" y1="3" x2="12" y2="15" />
          </svg>
        </div>

        <h2 className="upload-heading">Upload Your Excel or CSV File</h2>
        <p className="upload-subtext">
          Drop your spreadsheet here to inspect it and clean any issues. Your original file stays 100% private on your computer.
        </p>

        <div className="file-specs">
          <span>Supported: .csv, .xlsx</span>
          <span>•</span>
          <span>Max Size: 50 MiB</span>
          <span>•</span>
          <span>Local Storage Only</span>
        </div>

        <div
          style={{
            marginTop: "1.25rem",
            paddingTop: "1rem",
            borderTop: "1px dashed var(--border-subtle)",
            width: "100%",
            textAlign: "center"
          }}
          onClick={(e) => e.stopPropagation()}
        >
          <div style={{ fontSize: "0.8rem", color: "var(--text-secondary)", marginBottom: "0.65rem", fontWeight: 700, letterSpacing: "0.05em" }}>
            OR INSTANTLY TEST WITH CURATED REAL-WORLD DATASETS:
          </div>
          <div style={{ display: "flex", gap: "0.85rem", justifyContent: "center", flexWrap: "wrap" }}>
            <button
              type="button"
              id="load-workforce-sample-btn"
              className="btn btn-secondary"
              style={{
                fontSize: "0.88rem",
                padding: "0.45rem 1.15rem",
                background: "rgba(99, 102, 241, 0.12)",
                borderColor: "rgba(99, 102, 241, 0.35)",
                color: "#a5b4fc",
                fontWeight: 600,
                cursor: "pointer"
              }}
              onClick={() => handleLoadSample("executive_workforce.csv", EXECUTIVE_WORKFORCE_CSV)}
            >
              💼 Executive Workforce (Clean, 16 rows)
            </button>
            <button
              type="button"
              id="load-cleaning-sample-btn"
              className="btn btn-secondary"
              style={{
                fontSize: "0.88rem",
                padding: "0.45rem 1.15rem",
                background: "rgba(16, 185, 129, 0.12)",
                borderColor: "rgba(16, 185, 129, 0.35)",
                color: "#6ee7b7",
                fontWeight: 600,
                cursor: "pointer"
              }}
              onClick={() => handleLoadSample("sample_cleaning_journey.csv", CLEANING_JOURNEY_CSV)}
            >
              🧹 Data Cleaning Journey (5 Quality Issues)
            </button>
          </div>
        </div>
      </div>

      {selectedFile && (
        <div className="selected-file-box">
          <div className="file-info-group">
            <span className="file-icon-badge">
              {selectedFile.name.split(".").pop()?.toUpperCase() || "FILE"}
            </span>
            <div>
              <div className="file-name">{selectedFile.name}</div>
              <div className="file-size">{formatFileSize(selectedFile.size)}</div>
            </div>
          </div>

          <div style={{ display: "flex", gap: "0.85rem", alignItems: "center", flexWrap: "wrap" }}>
            <input
              type="text"
              className="upload-label-input"
              placeholder="Dataset label (optional)"
              value={datasetName}
              onChange={(e) => setDatasetName(e.target.value)}
              style={{
                background: "var(--bg-primary)",
                border: "1px solid var(--border-subtle)",
                borderRadius: "var(--radius-sm)",
                padding: "0.65rem 1rem",
                color: "var(--text-primary)",
                fontSize: "0.95rem",
                outline: "none",
              }}
            />
            <button
              className="btn btn-primary"
              style={{ fontSize: "0.95rem", padding: "0.7rem 1.6rem" }}
              onClick={(e) => {
                e.stopPropagation();
                triggerUpload();
              }}
              disabled={isUploading}
            >
              {isUploading ? "Uploading & Inspecting..." : "Upload & Inspect"}
            </button>
          </div>
        </div>
      )}

      {isUploading && uploadProgress !== null && (
        <div style={{ marginTop: "1rem" }}>
          <div style={{ display: "flex", justifyContent: "space-between", fontSize: "0.8rem", color: "var(--text-muted)" }}>
            <span>Processing and calculating deterministic fingerprints...</span>
            <span>{uploadProgress}%</span>
          </div>
          <div className="progress-container">
            <div className="progress-bar" style={{ width: `${uploadProgress}%` }} />
          </div>
        </div>
      )}
    </div>
  );
};
