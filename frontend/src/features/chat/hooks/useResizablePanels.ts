import React, { useEffect, useRef, useState } from 'react';

export function useResizablePanels() {
  const containerRef = useRef<HTMLDivElement>(null);
  const dragModeRef = useRef<'left' | 'right' | null>(null);

  const [leftWidth, setLeftWidth] = useState<number>(() => {
    const saved = localStorage.getItem('copilot_left_width');
    return saved ? parseInt(saved, 10) : 280;
  });
  const [rightWidth, setRightWidth] = useState<number>(() => {
    const saved = localStorage.getItem('copilot_right_width');
    return saved ? parseInt(saved, 10) : 420;
  });

  const [isDraggingLeft, setIsDraggingLeft] = useState(false);
  const [isDraggingRight, setIsDraggingRight] = useState(false);

  const startDragLeft = (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    dragModeRef.current = 'left';
    setIsDraggingLeft(true);
    document.body.style.cursor = 'col-resize';
    document.body.style.userSelect = 'none';
  };

  const startDragRight = (e: React.MouseEvent) => {
    e.preventDefault();
    e.stopPropagation();
    dragModeRef.current = 'right';
    setIsDraggingRight(true);
    document.body.style.cursor = 'col-resize';
    document.body.style.userSelect = 'none';
  };

  useEffect(() => {
    const handleMouseMove = (e: MouseEvent) => {
      const mode = dragModeRef.current;
      if (!mode || !containerRef.current) return;
      const rect = containerRef.current.getBoundingClientRect();

      if (mode === 'left') {
        const rawWidth = e.clientX - rect.left;
        const newWidth = Math.min(Math.max(rawWidth, 210), 450);
        setLeftWidth(newWidth);
        localStorage.setItem('copilot_left_width', String(newWidth));
      } else if (mode === 'right') {
        const rawWidth = rect.right - e.clientX;
        const newWidth = Math.min(Math.max(rawWidth, 310), 650);
        setRightWidth(newWidth);
        localStorage.setItem('copilot_right_width', String(newWidth));
      }
    };

    const handleMouseUp = () => {
      if (dragModeRef.current) {
        dragModeRef.current = null;
        setIsDraggingLeft(false);
        setIsDraggingRight(false);
        document.body.style.cursor = '';
        document.body.style.userSelect = '';
      }
    };

    window.addEventListener('mousemove', handleMouseMove);
    window.addEventListener('mouseup', handleMouseUp);

    return () => {
      window.removeEventListener('mousemove', handleMouseMove);
      window.removeEventListener('mouseup', handleMouseUp);
    };
  }, []);

  return {
    containerRef,
    leftWidth,
    rightWidth,
    isDraggingLeft,
    isDraggingRight,
    startDragLeft,
    startDragRight,
  };
}
