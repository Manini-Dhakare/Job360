"use client";

import React, { useEffect, useRef, useState } from "react";
import {
  motion,
  useMotionValue,
  useReducedMotion,
  useSpring,
  useTransform,
} from "framer-motion";

interface SpringTiltCardProps {
  children: React.ReactNode;
  className?: string;
  maxTilt?: number;
}

const SPRING_CONFIG = {
  stiffness: 260,
  damping: 24,
  mass: 0.6,
};

/**
 * Interactive 3D tilt card powered by Framer Motion spring physics.
 * Tracks cursor position to drive rotateX, rotateY, and a dynamic shadow,
 * and automatically disables on touch devices or when reduced motion is preferred.
 */
export function SpringTiltCard({
  children,
  className = "",
  maxTilt = 8,
}: SpringTiltCardProps) {
  const cardRef = useRef<HTMLDivElement>(null);
  const prefersReducedMotion = useReducedMotion() ?? false;
  const [isTouchDevice, setIsTouchDevice] = useState(false);

  useEffect(() => {
    const mq = window.matchMedia("(hover: none), (pointer: coarse)");
    const update = () => setIsTouchDevice(mq.matches);
    update();
    mq.addEventListener("change", update);
    return () => mq.removeEventListener("change", update);
  }, []);

  const disabled = prefersReducedMotion || isTouchDevice;

  // Normalized cursor position from -0.5 to 0.5
  const rawX = useMotionValue(0);
  const rawY = useMotionValue(0);

  const springX = useSpring(rawX, SPRING_CONFIG);
  const springY = useSpring(rawY, SPRING_CONFIG);

  const rotateX = useTransform(springY, [-0.5, 0.5], [maxTilt, -maxTilt]);
  const rotateY = useTransform(springX, [-0.5, 0.5], [-maxTilt, maxTilt]);

  const shadowX = useTransform(springX, [-0.5, 0.5], [14, -14]);
  const shadowY = useTransform(springY, [-0.5, 0.5], [14, -14]);
  const boxShadow = useTransform(
    [shadowX, shadowY],
    ([x, y]: number[]) =>
      `${x.toFixed(1)}px ${(y + 12).toFixed(1)}px 32px -8px rgba(0, 0, 0, 0.45), 0 4px 16px -4px rgba(0, 0, 0, 0.25)`
  );

  const handleMouseMove = (e: React.MouseEvent<HTMLDivElement>) => {
    if (disabled || !cardRef.current) return;
    const rect = cardRef.current.getBoundingClientRect();
    const nx = (e.clientX - rect.left) / rect.width - 0.5;
    const ny = (e.clientY - rect.top) / rect.height - 0.5;
    rawX.set(nx);
    rawY.set(ny);
  };

  const handleMouseLeave = () => {
    rawX.set(0);
    rawY.set(0);
  };

  if (disabled) {
    return <div className={className}>{children}</div>;
  }

  return (
    <motion.div
      ref={cardRef}
      onMouseMove={handleMouseMove}
      onMouseLeave={handleMouseLeave}
      style={{
        transformPerspective: 1000,
        transformStyle: "preserve-3d",
        rotateX,
        rotateY,
        boxShadow,
      }}
      whileHover={{ scale: 1.015 }}
      transition={{ scale: { type: "spring", stiffness: 300, damping: 26 } }}
      className={`will-change-transform ${className}`}
    >
      {children}
    </motion.div>
  );
}
