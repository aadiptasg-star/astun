def main():
    import cv2
    from ultralytics import YOLO
    import time
    
    print("Loading YOLOv8n model...")
    model = YOLO("yolov8x.pt")
    print("Model loaded.")
    
    print("Opening webcam...")
    cap = cv2.VideoCapture(0)
    
    if not cap.isOpened():
        print("ERROR: Could not open webcam.")
    else:
        print("Webcam open. Press 'q' to quit.")
    
        prev_time = time.time()
    
        while True:
            ret, frame = cap.read()
            if not ret:
                print("ERROR: Could not read frame.")
                break
    
            results = model(frame, device=0, verbose=False)
            annotated_frame = results[0].plot()
    
            # Calculate and overlay real-time FPS
            current_time = time.time()
            fps = 1 / (current_time - prev_time)
            prev_time = current_time
            cv2.putText(
                annotated_frame, f"FPS: {fps:.1f}", (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2
            )
    
            cv2.imshow("ASTUN Vision - Live Detection (press 'q' to quit)", annotated_frame)
    
            if cv2.waitKey(1) & 0xFF == ord('q'):
                break
    
        cap.release()
        cv2.destroyAllWindows()
        print("Webcam closed.")


if __name__ == "__main__":
    main()
